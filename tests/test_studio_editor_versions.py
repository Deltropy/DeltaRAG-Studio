import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from deltarag.config import DeltaRAGConfig
from deltarag.directory_binding import manifest_path
from deltarag.engine.service import DeltaRAGService
from deltarag.interfaces.api import create_app
from deltarag.models import ConcurrencyConflictError


def make_service(tmp_path):
    cfg = DeltaRAGConfig()
    cfg.storage.sqlite_path = str(tmp_path / "studio.db")
    cfg.storage.cas_dir = str(tmp_path / "blobs")
    cfg.models.embedding.provider = "mock"
    cfg.models.reranker.provider = "none"
    return DeltaRAGService(cfg)


def test_studio_metadata_lifecycle_and_scope(tmp_path):
    with TestClient(create_app(make_service(tmp_path))) as client:
        auth = client.post("/api/v1/auth/register", json={
            "username": "owner", "email": "owner@example.test", "password": "test-only-password",
        })
        client.headers.update({"Authorization": f"Bearer {auth.json()['token']}"})
        docs = "/api/v1/collections/default/documents"
        base = {"external_id": "guide.md", "content": "Orchid policy"}
        url = docs + "/upsert-text"
        first = client.post(url, json={**base, "expect_version": 0, "metadata": {"team": "A"}})
        assert first.status_code == 200, first.text
        lineage = first.json()["lineage_id"]
        versions = f"/api/v1/collections/default/lineages/{lineage}/versions"
        assert client.get(docs + "/guide.md/content").json()["metadata"] == {"team": "A"}
        assert client.post(url, json={**base, "expect_version": 0}).status_code == 409
        second = client.post(url, json={**base, "expect_version": 1, "metadata": {"team": "B"}})
        assert second.json()["version"] == 2
        assert client.post(url, json={**base, "expect_version": 1, "metadata": {}}).status_code == 409
        assert client.get(versions + "/1/metadata").json() == {"team": "A"}
        assert client.get(versions + "/2/metadata").json() == {"team": "B"}
        assert client.get(versions + "/9/metadata").status_code == 404
        assert client.post("/api/v1/collections", json={"name": "other"}).is_success
        assert client.get(versions.replace("/default/", "/other/") + "/1/metadata").status_code == 404
        assert client.post(url, json={**base, "content": "new", "expect_version": 2}).is_success
        assert client.get(versions + "/3/metadata").json() == {"team": "B"}
        assert client.post(url, json={**base, "content": "new", "expect_version": 3, "metadata": {}}).is_success
        assert client.get(docs + "/guide.md/content").json()["metadata"] == {}
        assert client.post(url, json={**base, "expect_version": -1}).status_code == 422


@pytest.mark.asyncio
async def test_two_writers_cannot_replace_the_same_bound_revision(tmp_path):
    service = make_service(tmp_path)
    await service.storage.init()
    try:
        args = {"collection_name": "default", "external_id": "guide.md"}
        await service.upsert_text(**args, text_content="first")
        path = manifest_path(service.cfg, "default")
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"root": str(tmp_path), "files": {"guide.md": {}}}))
        with pytest.raises(ValueError, match="field names"):
            await service.upsert_text(**args, text_content="invalid", metadata={"?": "x"}, expect_version=1)
        assert not (tmp_path / "guide.md").exists()
        results = await asyncio.gather(*(
            service.upsert_text(**args, text_content=text, expect_version=1) for text in ("blue", "green")
        ), return_exceptions=True)
        assert sum(isinstance(result, ConcurrencyConflictError) for result in results) == 1, results
        current = await service.document_editor_content("default", "guide.md")
        assert current["version"] == 2
        assert current["content"] == (tmp_path / "guide.md").read_text()
    finally:
        await service.storage.close()
