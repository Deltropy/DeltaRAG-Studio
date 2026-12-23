import httpx
import pytest

from deltarag.config import DeltaRAGConfig
from deltarag.engine.service import DeltaRAGService
from deltarag.interfaces.api import create_app


@pytest.mark.asyncio
async def test_multipart_document_scope_and_invalid_dates(tmp_path):
    cfg = DeltaRAGConfig()
    cfg.storage.sqlite_path = str(tmp_path / "studio.db")
    cfg.storage.cas_dir = str(tmp_path / "blobs")
    cfg.models.embedding.provider = "mock"
    cfg.models.reranker.provider = "none"
    svc = DeltaRAGService(cfg)
    await svc.storage.init()
    try:
        _, token = await svc.rbac.register(
            email="owner@example.test", username="owner", password="testpassword",
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(svc)), base_url="http://test",
            headers={"Authorization": f"Bearer {token}"},
        ) as client:
            base = "/api/v1/collections"
            created = await client.post(base, json={"name": "studio"})
            url = f"{base}/{created.json()['name']}"
            for external_id in ("a.md", "b.md", "c.md"):
                response = await client.post(
                    f"{url}/documents/upsert-text",
                    json={"external_id": external_id, "content": f"ORCHID {external_id}"},
                )
                assert response.status_code == 200, response.text
            docs = (await client.get(f"{url}/documents")).json()
            fields = [("query", (None, "ORCHID")), ("tree_boost_enabled", (None, "false"))]
            fields += [("lineage_ids", (None, doc["lineage_id"])) for doc in docs[:2]]
            endpoint = f"{url}/search-multimodal"
            found = await client.post(endpoint, files=fields)
            assert found.status_code == 200, found.text
            assert {hit["chunk"]["lineage_id"] for hit in found.json()["hits"]} == {
                doc["lineage_id"] for doc in docs[:2]
            }
            for key, value in (("at_time", "bad"), ("at_tx_time", "bad"), ("lineage_ids", " ")):
                bad = await client.post(endpoint, files=[*fields, (key, (None, value))])
                assert bad.status_code == 422, bad.text
    finally:
        await svc.storage.close()
