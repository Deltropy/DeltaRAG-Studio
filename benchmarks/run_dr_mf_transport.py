"""Offline DR-MF-02/03 parity probe. Real HTTP and MCP on one throwaway Studio."""

import argparse
import asyncio
import json
import secrets
import tempfile
from pathlib import Path

import httpx
from mcp import MCPError

from deltarag.config import DeltaRAGConfig
from tests.test_mcp_readonly_client import query_client, studio_url, tool_text

BASE = "/api/v1/collections/default"
QUERY = "ORCHID_FILTER"
PAST = "2021-01-01T00:00:00+00:00"
CASES = {
    "all": {},
    "only_a": {"metadata_filter": {"dept": {"eq": "A"}}},
    "none": {"metadata_filter": {"dept": {"eq": "Z"}}},
    "missing_key": {"metadata_filter": {"absent": {"eq": "A"}}},
    "invalid": {"metadata_filter": {"dept": {"contains": "A"}}},
}
EXPECTED = {"all": "AB", "only_a": "A", "none": "", "missing_key": "", "invalid": "invalid"}


async def seed(rest):
    auth = await rest.post(
        "/api/v1/auth/register",
        json={
            "email": "owner@example.test",
            "username": "owner",
            "password": secrets.token_urlsafe(24),
        },
    )
    rest.headers["Authorization"] = "Bearer " + auth.raise_for_status().json()["token"]
    ids = {}
    for dept in "AB":
        response = await rest.post(
            BASE + "/documents/upsert-text",
            json={
                "external_id": f"{dept}.md",
                "content": f"{QUERY} document {dept}",
                "metadata": {"dept": dept},
                "valid_from": "2020-01-01T00:00:00Z",
            },
        )
        ids[response.raise_for_status().json()["lineage_id"]] = dept
    key = await rest.post(
        "/api/v1/workspaces/default/api-keys",
        json={
            "name": "Read only",
            "scopes": ["search:read", "time_travel:read"],
        },
    )
    return ids, key.raise_for_status().json()["plaintext"]


def labels(rows, ids):
    return "".join(sorted({ids[row["lineage_id"]] for row in rows}))


async def http_matrix(rest, ids, *, route=None, past=False):
    rows = {}
    for name, filters in CASES.items():
        body = {"query": QUERY, "tree_boost_enabled": False, **filters}
        if past:
            body.update(temporal_mode="point_in_time", at_time=PAST)
        if route:
            body["route_mode"] = route
        response = await rest.post(BASE + ("/retrieve" if route else "/search"), json=body)
        if response.status_code == 422 and name != "all":
            rows[name] = "invalid"
            continue
        result = response.raise_for_status().json()
        hits = (result["search"] if route else result)["hits"]
        rows[name] = labels([hit["chunk"] for hit in hits], ids)
    return rows


async def mcp_matrix(client, tool, ids):
    args = {"query": QUERY, "collection": "default"}
    if tool == "time_travel_search":
        args["at_time"] = PAST
    if tool == "routed_search":
        args["route_mode"] = "corpus_hybrid"
    rows = {}
    for name, filters in CASES.items():
        try:
            response = await client.call_tool(tool, {**args, **filters})
        except MCPError as exc:
            if not filters or "metadata_filter" not in str(exc):
                raise
            rows[name] = "rejected"
            continue
        if response.is_error:
            message = tool_text(response, denied=True)
            if not filters or "metadata_filter" not in message:
                raise RuntimeError(f"Unrelated error calling {tool}")
            rows[name] = "rejected"
        else:
            rows[name] = labels(json.loads(tool_text(response))["results"], ids)
    return rows


async def probe(directory):
    cfg = DeltaRAGConfig()
    cfg.storage.backend = "sqlite"
    cfg.storage.sqlite_path = str(directory / "probe.db")
    cfg.storage.cas_dir = str(directory / "blobs")
    cfg.server.host = "127.0.0.1"
    cfg.models.embedding.provider = "mock"
    cfg.models.reranker.provider = "none"
    cfg.lab.async_ingest_pipeline = False
    async with (
        studio_url(cfg) as url,
        httpx.AsyncClient(
            base_url=url,
            trust_env=False,
            timeout=20,
        ) as rest,
    ):
        ids, key = await seed(rest)
        result = {
            "search": await http_matrix(rest, ids),
            "history": await http_matrix(rest, ids, past=True),
            "auto": await http_matrix(rest, ids, route="auto"),
            "corpus_hybrid": await http_matrix(rest, ids, route="corpus_hybrid"),
        }
        async with query_client(url, key) as client:
            schemas = {t.name: t.input_schema for t in (await client.list_tools()).tools}
            for tool in ("search_latest", "time_travel_search", "routed_search"):
                result[tool] = {
                    "advertised": "metadata_filter" in schemas[tool]["properties"],
                    "calls": await mcp_matrix(client, tool, ids),
                }
    return result


def gaps(report):
    """Require schema discovery AND observed parity. Rejection alone is not support."""
    failures = []
    for layer in ("auto", "corpus_hybrid", "search_latest", "time_travel_search", "routed_search"):
        item = report[layer]
        if "calls" in item:
            if not item["advertised"]:
                failures.append(f"{layer}.schema")
            item = item["calls"]
        for name, expected in EXPECTED.items():
            if name == "invalid" and item.get(name) == "rejected":
                continue
            if item.get(name) != expected:
                failures.append(f"{layer}.{name}")
    return failures


def validate_controls(result):
    if result["search"] != EXPECTED or result["history"] != EXPECTED:
        raise ValueError("Invalid REST controls")
    for name, row in result.items():
        if row.get("calls", row)["all"] != EXPECTED["all"]:
            raise ValueError(f"Invalid unfiltered control: {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-support", action="store_true")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        report = asyncio.run(probe(Path(tmp)))
    validate_controls(report)
    failures = gaps(report)
    print(json.dumps({"results": report, "gaps": failures}, indent=2, sort_keys=True))
    if options.require_support and failures:
        raise SystemExit(1)
