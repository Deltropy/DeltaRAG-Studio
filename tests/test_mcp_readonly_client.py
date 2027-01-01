"""Run the official MCP client against Studio's actual HTTP listener and both stores."""

from __future__ import annotations

import asyncio
import json
import os
import socket
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import httpx
import httpx2
import pymupdf
import pytest
import pytest_asyncio
import uvicorn
from mcp import ClientSession, MCPError, types
from mcp.client.streamable_http import streamable_http_client

from deltarag.config import DeltaRAGConfig
from deltarag.engine.service import DeltaRAGService
from deltarag.interfaces.api import create_app
from deltarag.models import RoutedSearchRequest


@pytest_asyncio.fixture(params=["sqlite", "postgres"])
async def query_config(request, tmp_path):
    cfg = DeltaRAGConfig()
    cfg.storage.backend = request.param
    cfg.storage.sqlite_path = str(tmp_path / "mcp.db")
    cfg.storage.cas_dir = str(tmp_path / "blobs")
    cfg.server.host = "127.0.0.1"
    cfg.models.embedding.provider = "mock"
    cfg.models.reranker.provider = "none"
    cfg.lab.async_ingest_pipeline = False
    if request.param == "sqlite":
        yield cfg
        return
    if os.getenv("DELTARAG_RUN_DOCKER_TESTS") != "1":
        pytest.skip("Enable real PostgreSQL with DELTARAG_RUN_DOCKER_TESTS=1")

    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    dsn = os.environ["DELTARAG_TEST_POSTGRES_DSN"]
    database = f"mcp_readonly_{uuid4().hex}"
    cfg.storage.postgres_dsn = make_conninfo(dsn, dbname=database)
    schema = Path(__file__).resolve().parents[1] / "sql" / "001_init.sql"
    async with await psycopg.AsyncConnection.connect(dsn, autocommit=True) as admin:
        await admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        try:
            async with await psycopg.AsyncConnection.connect(
                cfg.storage.postgres_dsn, autocommit=True
            ) as connection:
                await connection.execute(schema.read_text(encoding="utf-8"))
            yield cfg
        finally:
            await admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))


@asynccontextmanager
async def studio_url(cfg):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        host, port = listener.getsockname()
        app = create_app(DeltaRAGService(cfg))
        server = uvicorn.Server(uvicorn.Config(app, lifespan="on", log_level="warning"))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(15):
                while not server.started:
                    if task.done():
                        await task
                        pytest.fail("Studio did not start")
                    await asyncio.sleep(0.01)
            yield f"http://{host}:{port}"
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=15)


def handbook_pdf(marker):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text(
            (50, 70), "Cover sheet listing the handbook editors and the publication information.",
        )
        pdf.new_page().insert_text(
            (50, 70), f"Orchid checkpoint {marker} sets the approval procedure for the operations group.",
        )
        return pdf.tobytes()


async def upload_handbook(rest, marker, valid_from):
    response = await rest.post(
        "/api/v1/collections/default/documents/upsert-file",
        data={"external_id": "handbook.pdf", "title": "Operations handbook", "valid_from": valid_from},
        files={"file": ("handbook.pdf", handbook_pdf(marker), "application/pdf")},
    )
    assert response.status_code == 200, response.text
    return response.json()


@asynccontextmanager
async def query_client(url, key, *, event_hooks=None):
    async with (
        httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {key}"}, trust_env=False, event_hooks=event_hooks,
        ) as http,
        streamable_http_client(f"{url}/mcp", http_client=http) as (read, write),
        ClientSession(read, write, read_timeout_seconds=10) as client,
    ):
        initialized = await client.initialize()
        assert initialized.server_info.name == "DeltaRAG"
        yield client


def tool_text(result, *, denied=False):
    assert isinstance(result, types.CallToolResult)
    assert result.is_error == denied, result.content
    content, = result.content
    assert isinstance(content, types.TextContent)
    return content.text


async def test_mcp_readonly_query_over_streamable_http(query_config):
    keys = "/api/v1/workspaces/default/api-keys"
    async with studio_url(query_config) as url, httpx.AsyncClient(
        base_url=url, trust_env=False, timeout=20,
    ) as rest:
        register = await rest.post("/api/v1/auth/register", json={
            "email": "owner@example.test", "username": "owner", "password": "local-test-password",
        })
        assert register.status_code == 200, register.status_code
        rest.headers["Authorization"] = f"Bearer {register.json()['token']}"
        workspace = await rest.post("/api/v1/tenants", json={"name": "Second workspace"})
        assert workspace.is_success, workspace.text
        other = workspace.json()
        foreign_collection = f"{other['slug']}-kb"
        switch = "/api/v1/auth/switch-tenant"
        assert (await rest.post(switch, json={"tenant_id": other["tenant_id"]})).is_success
        seeded = await rest.post(f"/api/v1/collections/{foreign_collection}/documents/upsert-text", json={
            "external_id": "other-note.md",
            "content": "Jasmine checkpoint records the procedure for the operations team in the second workspace.",
        })
        assert seeded.is_success, seeded.text
        assert (await rest.post(switch, json={"tenant_id": "default"})).is_success

        old = await upload_handbook(rest, "COPPER", "2020-01-01T00:00:00+00:00")
        new = await upload_handbook(rest, "SILVER", "2021-01-01T00:00:00+00:00")
        assert old["lineage_id"] == new["lineage_id"]
        assert (old["version"], new["version"]) == (1, 2)

        async def issue(name, scopes, *, workspace_id="default"):
            response = await rest.post(
                f"/api/v1/workspaces/{workspace_id}/api-keys", json={"name": name, "scopes": scopes},
            )
            assert response.is_success, response.status_code
            return response.json()

        current_key = await issue("Current queries", ["search:read"])
        history_key = await issue("Current and historical queries", ["search:read", "time_travel:read"])
        docs_key = await issue("Catalogue reads", ["docs:read"])
        foreign_key = await issue("Second workspace queries", ["search:read"], workspace_id=other["tenant_id"])
        foreign_docs_key = await issue("Second workspace catalogue", ["docs:read"], workspace_id=other["tenant_id"])
        foreign = {"query": "Jasmine checkpoint", "collection": foreign_collection}
        async with query_client(url, foreign_key["plaintext"]) as client:
            result = json.loads(tool_text(await client.call_tool("search_latest", foreign)))
            assert any("Jasmine checkpoint" in row["context_envelope"] for row in result["results"])
        query = {"query": "Orchid checkpoint", "lineage_ids": [new["lineage_id"]]}
        latest = {**query, "collection": "default"}
        past = {**query, "at_time": "2020-06-01T00:00:00+00:00"}

        def cite(result, version, marker):
            rows = json.loads(tool_text(result))["results"]
            other_marker = "COPPER" if marker == "SILVER" else "SILVER"
            assert all(other_marker not in row["context_envelope"] for row in rows)
            hit = next(row for row in rows if marker in row["context_envelope"])
            assert hit["version"] == version
            assert (hit["collection"], hit["doc_title"], hit["lineage_id"]) == (
                "default", "Operations handbook", new["lineage_id"],
            )
            return hit.get("page_num")

        async with query_client(url, current_key["plaintext"]) as client:
            tools = {tool.name for tool in (await client.list_tools()).tools}
            assert {"search_latest", "time_travel_search", "list_collections", "list_files"} <= tools
            assert cite(await client.call_tool("search_latest", latest), 2, "SILVER") == 2
            denied = await client.call_tool("time_travel_search", {**past, "collection": "default"})
            assert tool_text(denied, denied=True)
            for tool, args in (("list_collections", {}), ("list_files", {"collection": "default"})):
                assert tool_text(await client.call_tool(tool, args), denied=True)

        async with query_client(url, docs_key["plaintext"]) as client:
            listed = json.loads(tool_text(await client.call_tool("list_collections", {})))
            assert [col["name"] for col in listed["collections"]] == ["default"]
            assert listed["collections"][0]["document_count"] >= 1
            files = json.loads(tool_text(await client.call_tool("list_files", {})))
            assert (files["collection"], files["total"], files["returned"]) == ("default", 1, 1)
            assert [(row["external_id"], row["lineage_id"], row["current_version"]) for row in files["files"]] == [
                ("handbook.pdf", new["lineage_id"], 2)
            ]
            paged = json.loads(
                tool_text(await client.call_tool("list_files", {"limit": 1, "offset": 1}))
            )
            assert (paged["total"], paged["returned"], paged["files"]) == (1, 0, [])
            missing = await client.call_tool("list_files", {"collection": "no-such-kb"})
            # The reason must survive the transport: an agent can only correct a mistyped name
            # if the tool result names it, and branch on the leading code.
            text = tool_text(missing, denied=True)
            assert "not_found: Collection 'no-such-kb' not found." in text
            foreign_files = await client.call_tool("list_files", {"collection": foreign_collection})
            assert tool_text(foreign_files, denied=True)

        async with query_client(url, foreign_docs_key["plaintext"]) as client:
            listed = json.loads(tool_text(await client.call_tool("list_collections", {})))
            assert [col["name"] for col in listed["collections"]] == [foreign_collection]
            files = json.loads(tool_text(await client.call_tool("list_files", {"collection": foreign_collection})))
            assert [row["external_id"] for row in files["files"]] == ["other-note.md"]
            cross = await client.call_tool("list_files", {"collection": "default"})
            assert tool_text(cross, denied=True)

        statuses = []

        async def record_status(response):
            statuses.append(response.status_code)

        async with query_client(
            url, history_key["plaintext"], event_hooks={"response": [record_status]},
        ) as client:
            for tool, args in (
                ("search_latest", foreign),
                ("time_travel_search", {**past, "collections": ["default", foreign_collection]}),
            ):
                denied = await client.call_tool(tool, args)
                assert tool_text(denied, denied=True)

            doc = {"collection": "default", "external_id": "handbook.pdf"}
            denied = await client.call_tool("upsert_document", {**doc, "content": "New handbook text."})
            assert tool_text(denied, denied=True)
            for purge in (False, True):
                denied = await client.call_tool("delete_document", {**doc, "hard_delete": purge})
                assert tool_text(denied, denied=True)

            assert cite(await client.call_tool("search_latest", latest), 2, "SILVER") == 2
            history_pages = [
                cite(await client.call_tool("time_travel_search", {**past, **target}), 1, "COPPER")
                for target in ({"collection": "default"}, {"collections": ["default"]})
            ]

            revoked = await rest.delete(f"{keys}/{history_key['key']['key_id']}")
            assert revoked.is_success and revoked.json() == {"revoked": True}
            # Unlike tool-level denials, a revoked credential fails before JSON-RPC dispatch.
            before = len(statuses)
            with pytest.raises(MCPError):
                await client.call_tool("search_latest", latest)
            assert statuses[before:] == [401]

        assert history_pages == [2, 2]


async def test_request_budgets_over_http_and_mcp(query_config, monkeypatch):
    from starlette import formparsers

    from deltarag.engine.retrieval import TemporalRetrievalEngine
    from deltarag.interfaces.routers import documents
    from deltarag.retrieval_budget import MAX_QUERY_CHARS, MAX_QUERY_TERMS, MAX_SEARCH_JSON_BYTES

    # Exercise all the same boundaries without a 100 MiB test fixture.
    monkeypatch.setattr(documents, "MAX_DOCUMENT_UPLOAD_BYTES", 2048)
    monkeypatch.setattr(documents, "DOCUMENT_MULTIPART_OVERHEAD_BYTES", 1024)

    spools = []
    create_spool = formparsers.SpooledTemporaryFile

    def track_spool(*args, **kwargs):
        kwargs["max_size"] = 64  # Force real spooling with a small stream.
        file = create_spool(*args, **kwargs)
        spools.append(file)
        return file

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", track_spool)
    original_embed = TemporalRetrievalEngine._embed_query_safe
    queries = []

    async def count_embed(self, modal, **kwargs):
        queries.append(modal.text)
        return await original_embed(self, modal, **kwargs)

    monkeypatch.setattr(TemporalRetrievalEngine, "_embed_query_safe", count_embed)

    async with studio_url(query_config) as url, httpx.AsyncClient(base_url=url, trust_env=False) as rest:
        register = await rest.post("/api/v1/auth/register", json={
            "email": "owner@example.test", "username": "owner", "password": "local-test-password",
        })
        assert register.is_success, register.text
        rest.headers["Authorization"] = f"Bearer {register.json()['token']}"
        collection = "/api/v1/collections/default"
        docs = f"{collection}/documents"
        sync_url, async_url = f"{docs}/upsert-file", f"{docs}/upsert-file-async"

        async with httpx.AsyncClient(base_url=url, trust_env=False) as anonymous:
            denied = await anonymous.post(sync_url, files={"file": ("denied.txt", b"sample")})
            assert denied.status_code in {401, 403}
            assert not spools  # Permission checked before form parsing.

        text = (b"Orchid warehouse manual. " * 100)[:2048]
        accepted = await rest.post(sync_url, files={"file": ("manual.txt", text)})
        assert accepted.status_code == 200, accepted.text
        accepted_async = await rest.post(async_url, files={"file": ("queued.txt", text)})
        assert accepted_async.status_code == 202, accepted_async.text
        for endpoint in (sync_url, async_url, "/api/v1/tools/ingest-file"):
            fields = {"collection": "default"} if endpoint.endswith("/tools/ingest-file") else None
            exact_file_limit = await rest.post(endpoint, data=fields, files={"file": ("over.txt", text + b" ")})
            assert exact_file_limit.status_code == 413

            count_before = len(spools)
            header_limit = await rest.post(endpoint, data=fields, files={"file": ("over.txt", text * 2)})
            assert header_limit.status_code == 413
            assert len(spools) == count_before

            boundary = "deltarag-fixture"
            start = (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="stream.txt"\r\n'
                "Content-Type: text/plain\r\n\r\n"
            ).encode()

            async def multipart_stream(start=start, boundary=boundary, count=count_before):
                yield start + text[:1024]
                async with asyncio.timeout(3):
                    while len(spools) == count or not spools[-1]._rolled:
                        await asyncio.sleep(0.005)
                yield text
                yield b"end" + f"\r\n--{boundary}--\r\n".encode()

            streamed = rest.build_request(
                "POST", endpoint, content=multipart_stream(),
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            )
            assert "content-length" not in streamed.headers
            response = await rest.send(streamed)
            assert response.status_code == 413, response.text
            assert len(spools) == count_before + 1
            assert spools[-1]._rolled and spools[-1].closed

        assert all(file.closed for file in spools)
        assert {row["external_id"] for row in (await rest.get(docs)).json()} <= {"manual.txt", "queued.txt"}

        long_query = "a" * (MAX_QUERY_CHARS + 1)
        assert (await rest.post(f"{collection}/search", json={"query": long_query})).status_code == 422
        too_many = " ".join(f"q{idx}" for idx in range(MAX_QUERY_TERMS + 1))
        for endpoint in ("search", "retrieve"):
            assert (await rest.post(f"{collection}/{endpoint}", json={"query": too_many})).status_code == 422
        assert (await rest.post(
            f"{collection}/search-multimodal", files={"query": (None, too_many)},
        )).status_code == 422
        assert (await rest.post(
            "/api/v1/interop/ask", json={"query": too_many},
        )).status_code == 422
        assert (await rest.post(
            f"{collection}/search", json={"query": "a" * MAX_SEARCH_JSON_BYTES},
        )).status_code == 413

        key = await rest.post("/api/v1/workspaces/default/api-keys", json={
            "name": "Query limit", "scopes": ["search:read", "time_travel:read"],
        })
        assert key.is_success, key.text
        async with query_client(url, key.json()["plaintext"]) as client:
            denied = await client.call_tool("search_latest", {"query": too_many, "collection": "default"})
            assert "lexical terms" in tool_text(denied, denied=True)
            denied = await client.call_tool("time_travel_search", {
                "query": too_many, "collection": "default", "at_time": "2020-01-01T00:00:00Z",
            })
            assert "lexical terms" in tool_text(denied, denied=True)
        assert queries == []  # Every rejection happened before the embedder.

        ordinary = await rest.post(f"{collection}/search", json={"query": "Orchid warehouse"})
        assert ordinary.status_code == 200, ordinary.text
        assert any(hit["chunk"]["external_id"] == "manual.txt" for hit in ordinary.json()["hits"])
        assert queries == ["Orchid warehouse"]


_PAST = "2021-01-01T00:00:00+00:00"
_FILTER = {"dept": {"eq": "A"}}
_QUERY = {"query": "ORCHID_FILTER", "collection": "default"}
_TOOLS = ("search_latest", "time_travel_search", "routed_search")


@asynccontextmanager
async def filtered_studio(config):
    async with studio_url(config) as url, httpx.AsyncClient(
        base_url=url, trust_env=False, timeout=20,
    ) as rest:
        register = await rest.post("/api/v1/auth/register", json={
            "email": "owner@example.test", "username": "owner", "password": "local-test-password",
        })
        rest.headers["Authorization"] = "Bearer " + register.raise_for_status().json()["token"]

        async def key(*scopes):
            response = await rest.post("/api/v1/workspaces/default/api-keys", json={
                "name": "Read " + scopes[-1], "scopes": scopes,
            })
            return response.raise_for_status().json()["plaintext"]

        async def put(name, **fields):
            response = await rest.post("/api/v1/collections/default/documents/upsert-text", json={
                "external_id": name, "content": f"ORCHID_FILTER document {name}",
                "valid_from": "2020-01-01T00:00:00Z", **fields,
            })
            return response.raise_for_status().json()

        async with query_client(url, await key("search:read", "time_travel:read")) as client:
            yield client, put, key, url


async def test_mcp_filter_schema_and_results(query_config):
    async with filtered_studio(query_config) as (client, put, _, _):
        docs = {d: await put(d + ".md", metadata={"dept": d, "day": "2024-03-01"}) for d in "AB"}
        schemas = {tool.name: tool.input_schema for tool in (await client.list_tools()).tools}
        for tool in _TOOLS:
            schema = schemas[tool]
            field = schema["properties"]["metadata_filter"]
            assert any(t["type"] == "object" for t in field["anyOf"])
            assert "metadata_filter" not in schema.get("required", [])
            args = dict(_QUERY)
            if tool == "time_travel_search":
                args["at_time"] = _PAST
            for empty in ({}, {"metadata_filter": None}, {"metadata_filter": {}}):
                payload = json.loads(tool_text(await client.call_tool(tool, {**args, **empty})))
                assert {r["lineage_id"] for r in payload["results"]} == {d["lineage_id"] for d in docs.values()}
            if tool == "routed_search" and "metadata_filter" not in RoutedSearchRequest.model_fields:
                result = await client.call_tool(tool, {**args, "metadata_filter": _FILTER})
                assert "invalid_argument: metadata_filter requires routed search support" in tool_text(result, denied=True)
                continue
            for filt, expected in [
                (_FILTER, "A"),
                ({"dept": {"in": ["Z", "B"]}, "day": {"gte": "2024-03-01", "lt": "2024-04-01"}}, "B"),
                ({"dept": {"eq": "Z"}}, ""),
                ({"absent": {"eq": "A"}}, ""),
                ({"day": {"lt": "2024-03-01"}}, ""),
                (_FILTER, "A"),
            ]:
                result = await client.call_tool(tool, {**args, "metadata_filter": filt})
                body = json.loads(tool_text(result))
                assert {(r["collection"], r["lineage_id"], r["version"]) for r in body["results"]} == {
                    ("default", docs[d]["lineage_id"], docs[d]["version"]) for d in expected
                }
                if tool == "routed_search":
                    assert not body["drilldown"]
                    assert body["routing"]["selected_mode"] == "corpus_hybrid"
                    assert body["routing"]["routing_reason"] == "metadata_filter"
            scoped = {**args, "lineage_ids": [docs["B"]["lineage_id"]], "metadata_filter": _FILTER}
            assert not json.loads(tool_text(await client.call_tool(tool, scoped)))["results"]


async def test_mcp_filter_refusals_and_permissions(query_config, monkeypatch):
    def no_media(*args, **kwargs):
        pytest.fail("unsupported media must be rejected before decoding")

    monkeypatch.setattr("deltarag.interfaces.mcp_server.decode_query_media", no_media)
    async with filtered_studio(query_config) as (client, _, key, url):
        for tool in _TOOLS:
            args = dict(_QUERY, metadata_filter=_FILTER)
            if tool == "time_travel_search":
                args["at_time"] = _PAST
            for bad in (
                "not-an-object", [], {"dept": {}}, {"dept": {"in": []}},
                {"dept": {"contains": "private-value"}}, {"date": {"gte": "2024-02-30"}},
                {"dept": {"eq": "A", "lt": "2025-01-01"}},
                {f"field{i}": {"eq": "A"} for i in range(17)},
            ):
                result = await client.call_tool(tool, {**args, "metadata_filter": bad})
                error = tool_text(result, denied=True)
                assert "invalid_argument:" in error and "metadata_filter" in error
                assert "private-value" not in error
            for typo in ("metadata_filters", "metadataFilter"):
                typo_args = {k: v for k, v in args.items() if k != "metadata_filter"}
                result = await client.call_tool(tool, {**typo_args, typo: _FILTER})
                assert "invalid_argument:" in tool_text(result, denied=True)
            for option in (
                {"query": " "}, {"collections": []}, {"collections": ["default"]},
                {"attachments": [{"filename": "x.txt", "data_base64": "!!!!"}]},
                {"structural_hop": True},
            ):
                result = await client.call_tool(tool, {**args, **option})
                error = tool_text(result, denied=True)
                assert "invalid_argument:" in error and "metadata_filter" in error
        async with query_client(url, await key("search:read")) as current:
            history = {**_QUERY, "at_time": _PAST, "metadata_filter": _FILTER}
            denied = await current.call_tool("time_travel_search", history)
            assert "forbidden:" in tool_text(denied, denied=True)
            image = {**_QUERY, "image_path": "not-a-file", "metadata_filter": _FILTER}
            denied = await current.call_tool("search_latest", image)
            assert "forbidden:" in tool_text(denied, denied=True)
        async with query_client(url, await key("docs:read")) as docs:
            for tool in ("search_latest", "routed_search"):
                denied = await docs.call_tool(tool, dict(_QUERY, metadata_filter=_FILTER))
                assert "forbidden:" in tool_text(denied, denied=True)


async def test_mcp_filter_historical_correction(query_config):
    async with filtered_studio(query_config) as (client, put, _, _):
        original = await put("policy.md", metadata={"dept": "A"})
        corrected = await put("policy.md", metadata={"dept": "B"})
        assert original["lineage_id"] == corrected["lineage_id"]
        for revision, dept in ((original, "A"), (corrected, "B")):
            for value in "AB":
                args = dict(
                    _QUERY, at_time=_PAST, as_known_at=revision["committed_at"],
                    metadata_filter={"dept": {"eq": value}},
                )
                body = json.loads(tool_text(await client.call_tool("time_travel_search", args)))
                assert {row["version"] for row in body["results"]} == (
                    {revision["version"]} if value == dept else set()
                )
        args = dict(_QUERY, at_time="2019-01-01T00:00:00Z", metadata_filter=_FILTER)
        assert not json.loads(tool_text(await client.call_tool("time_travel_search", args)))["results"]
        latest = dict(_QUERY, metadata_filter={"dept": {"eq": "B"}})
        inherited = await put("policy.md", content="ORCHID_FILTER updated policy", valid_from="2022-01-01T00:00:00Z")
        body = json.loads(tool_text(await client.call_tool("search_latest", latest)))
        assert {row["version"] for row in body["results"]} == {inherited["version"]}
        await put("policy.md", valid_from="2023-01-01T00:00:00Z", metadata={})
        assert not json.loads(tool_text(await client.call_tool("search_latest", latest)))["results"]


async def test_mcp_filter_before_top_k_and_threshold(query_config):
    async with filtered_studio(query_config) as (client, put, _, _):
        target = await put("target.md", content="Background ORCHID_FILTER notes", metadata={"dept": "A"})
        for i in range(101):
            await put(f"noise-{i}.md", content="ORCHID_FILTER", metadata={"dept": "B"})

        async def latest(**options):
            result = await client.call_tool("search_latest", dict(_QUERY, top_k=1, **options))
            return json.loads(tool_text(result))

        assert (await latest())["results"][0]["lineage_id"] != target["lineage_id"]
        found = await latest(metadata_filter=_FILTER, max_per_doc=1)
        assert [r["lineage_id"] for r in found["results"]] == [target["lineage_id"]]
        assert found["candidate_count"] == 1
        below = await latest(metadata_filter=_FILTER, min_score=found["best_score"] + 10)
        assert not below["results"] and below["abstention_reason"] == "below_min_score"
        assert below["candidate_count"] == 1 and below["above_threshold_count"] == 0
        empty = await latest(metadata_filter={"dept": {"eq": "Z"}})
        assert not empty["results"] and empty["abstention_reason"] == "no_candidates"
        assert empty["candidate_count"] == 0


async def test_mcp_filter_routed_combinations(query_config):
    async with filtered_studio(query_config) as (client, put, _, _):
        doc = await put("guide.md", metadata={"dept": "A"})
        args = dict(_QUERY, lineage_id=doc["lineage_id"], metadata_filter=_FILTER)
        for option in (
            {"route_mode": "blended"}, {"route_mode": "tree_drilldown"},
            {"version_a": 1}, {"section_path": "Access"}, {"temporal_mode": "timeline_diff"},
            {"intent_routing": True}, {"outline_rerank": True}, {"merge_evidence": True},
        ):
            result = await client.call_tool("routed_search", {**args, **option})
            error = tool_text(result, denied=True)
            assert "invalid_argument:" in error and "metadata_filter" in error
        result = await client.call_tool("routed_search", dict(args, route_mode="corpus_hybrid"))
        if "metadata_filter" not in RoutedSearchRequest.model_fields:
            assert "DR-MF-02" in tool_text(result, denied=True)
        else:
            body = json.loads(tool_text(result))
            assert {r["lineage_id"] for r in body["results"]} == {doc["lineage_id"]}
            assert body["routing"]["routing_reason"] == "explicit_mode"
