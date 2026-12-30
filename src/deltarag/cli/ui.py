"""Modern terminal rendering for the DeltaRAG CLI (zero third-party dependencies).

Respects NO_COLOR (https://no-color.org/), FORCE_COLOR, TERM=dumb, --no-color,
and non-TTY stdout/stderr so piped output stays clean and machine-friendly.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, TextIO

_RESET = "\x1b[0m"
_BOLD = "\x1b[1m"
_DIM = "\x1b[2m"
_RED = "\x1b[31m"
_GREEN = "\x1b[32m"
_YELLOW = "\x1b[33m"
_CYAN = "\x1b[36m"


def color_enabled(stream: TextIO | None = None, *, no_color: bool = False) -> bool:
    """Return True when ANSI styling should be emitted to *stream*."""
    if no_color:
        return False
    if os.environ.get("NO_COLOR", "") != "":
        return False
    if os.environ.get("TERM", "").lower() == "dumb":
        return False
    force = os.environ.get("FORCE_COLOR", "").strip().lower()
    if force and force not in {"0", "false"}:
        return True
    target = sys.stdout if stream is None else stream
    return bool(getattr(target, "isatty", lambda: False)())


def _style(text: str, code: str, *, color: bool) -> str:
    return f"{code}{text}{_RESET}" if color else text


def _truncate(text: str, limit: int = 120) -> str:
    cleaned = " ".join(str(text).split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(limit - 1, 1)].rstrip() + "…"


def render_table(
    headers: list[str],
    rows: list[list[str]],
    *,
    color: bool = False,
    empty_message: str = "(none)",
) -> str:
    """Render an aligned plain-text table suitable for terminals and pipes."""
    if not rows:
        return _style(empty_message, _DIM, color=color)
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            if idx < len(widths):
                widths[idx] = max(widths[idx], len(cell))
    header_line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)).rstrip()
    lines = [_style(header_line, _BOLD + _CYAN, color=color)]
    for row in rows:
        padded = [
            (row[i] if i < len(row) else "").ljust(widths[i])
            for i in range(len(headers))
        ]
        lines.append("  ".join(padded).rstrip())
    return "\n".join(lines)


def _render_version(payload: dict[str, Any], *, color: bool) -> str:
    lines = [_style(str(payload["version"]), _BOLD, color=color)]
    if payload.get("server_version"):
        compatible = bool(payload.get("compatible"))
        state = "compatible" if compatible else "different"
        badge = _style(state, _GREEN if compatible else _YELLOW, color=color)
        lines.append(f"server {payload['server_version']} ({badge})")
    return "\n".join(lines)


def _render_contexts(payload: dict[str, Any], *, color: bool) -> str:
    rows: list[list[str]] = []
    for item in payload["contexts"]:
        mark = "*" if item.get("current") else " "
        detail = str(item.get("host") or item.get("data_dir") or "")
        rows.append([mark, str(item.get("name", "")), str(item.get("kind", "")), detail])
    return render_table([" ", "NAME", "KIND", "TARGET"], rows, color=color, empty_message="No contexts configured.")


def _render_kbs(items: list[dict[str, Any]], *, color: bool) -> str:
    rows = [
        [
            str(item.get("name", "")),
            str(item.get("document_count", 0)),
            str(item.get("embedding_model") or ""),
            _truncate(str(item.get("description") or ""), 52),
        ]
        for item in items
    ]
    return render_table(
        ["NAME", "DOCS", "MODEL", "DESCRIPTION"],
        rows,
        color=color,
        empty_message="No knowledge bases found. Create one with `deltarag kb create <name>`.",
    )


def _render_documents(payload: dict[str, Any], *, color: bool) -> str:
    items = payload["documents"]
    rows = [
        [
            str(item.get("external_id", "")),
            f"v{item.get('current_version', 0)}",
            "deleted" if item.get("deleted") else "active",
            _truncate(str(item.get("title") or ""), 52),
        ]
        for item in items
    ]
    kb = payload.get("kb")
    header = f"{_style('kb:', _DIM, color=color)} {kb}\n" if kb else ""
    table = render_table(
        ["EXTERNAL ID", "VER", "STATUS", "TITLE"],
        rows,
        color=color,
        empty_message="No documents found.",
    )
    return header + table


def _render_versions(payload: dict[str, Any], *, color: bool) -> str:
    items = payload["versions"]
    rows = [
        [
            f"v{item.get('version', '')}",
            str(item.get("valid_from") or item.get("committed_at") or ""),
            _truncate(str(item.get("title") or item.get("change_summary") or ""), 56),
        ]
        for item in items
    ]
    return render_table(["VERSION", "TIMESTAMP", "SUMMARY"], rows, color=color, empty_message="No versions found.")


def _render_search(payload: dict[str, Any], *, color: bool) -> str:
    hits = payload.get("hits") if "hits" in payload else payload.get("results", [])
    if not isinstance(hits, list):
        return json.dumps(payload, ensure_ascii=False)
    if not hits:
        return _style("No matching passages found.", _DIM, color=color)
    blocks: list[str] = []
    for idx, hit in enumerate(hits, start=1):
        if not isinstance(hit, dict):
            blocks.append(f"{idx}. {hit}")
            continue
        score = hit.get("score")
        score_str = f"  ({_style(f'{float(score):.3f}', _CYAN, color=color)})" if isinstance(score, (int, float)) else ""
        doc_label = hit.get("external_id") or hit.get("title") or hit.get("lineage_id") or "document"
        ver = f" v{hit['version']}" if hit.get("version") else ""
        page = f" p.{hit['page']}" if hit.get("page") else ""
        section = f" · {hit['section_path']}" if hit.get("section_path") else ""
        heading = f"{_style(f'[{idx}]', _BOLD + _CYAN, color=color)} {_style(str(doc_label), _BOLD, color=color)}{ver}{page}{section}{score_str}"
        snippet = _truncate(str(hit.get("content") or hit.get("snippet") or hit.get("text") or ""), 200)
        blocks.append(f"{heading}\n    {snippet}" if snippet else heading)
    return "\n\n".join(blocks)


def _render_doctor(payload: dict[str, Any], *, color: bool) -> str:
    ok_mark = _style("✓", _GREEN, color=color)
    warn_mark = _style("!", _YELLOW, color=color)
    lines = [
        f"{ok_mark} {_style('DeltaRAG Studio', _BOLD, color=color)} {payload.get('version', '')} (Python {payload.get('python', '')})",
        f"{ok_mark} context: {payload.get('context', 'local')} ({payload.get('kind', 'local')})",
    ]
    if payload.get("data_dir"):
        lines.append(f"{ok_mark} data_dir: {payload['data_dir']}")
    if payload.get("host"):
        lines.append(f"{ok_mark} host: {payload['host']}")
    if payload.get("config_file"):
        lines.append(f"{ok_mark} config: {payload['config_file']}")
    if "schema_version" in payload:
        lines.append(
            f"{ok_mark} schema: v{payload['schema_version']} / expected v{payload.get('schema_expected', '')}"
        )
    if payload.get("parser") or payload.get("embedding_provider"):
        lines.append(
            f"{ok_mark} engine: parser={payload.get('parser', '')}  embed={payload.get('embedding_provider', '')}/{payload.get('embedding_model', '')}"
        )
    if "studio" in payload:
        studio_state = "bundled" if payload["studio"] else "not built"
        lines.append(f"{ok_mark} studio: {studio_state}")
    if isinstance(payload.get("remote"), dict):
        remote = payload["remote"]
        lines.append(f"{ok_mark} remote: status={remote.get('status', '')}  version={remote.get('version', '')}")
    warnings = payload.get("warnings") or []
    if warnings:
        lines.append("")
        lines.append(_style("Warnings:", _BOLD + _YELLOW, color=color))
        for item in warnings:
            lines.append(f"  {warn_mark} {item}")
    return "\n".join(lines)


def _render_sync(payload: dict[str, Any], *, color: bool) -> str:
    dry = " (dry-run)" if payload.get("dry_run") else ""
    title = _style(f"Sync complete{dry}", _BOLD + _GREEN, color=color)
    parts = [title]
    for key in ("kb", "path", "added", "updated", "unchanged", "pruned", "pulled", "skipped", "errors"):
        if key in payload:
            val = payload[key]
            rendered = json.dumps(val, ensure_ascii=False) if isinstance(val, (dict, list)) else str(val)
            parts.append(f"  {_style(key + ':', _DIM, color=color)} {rendered}")
    return "\n".join(parts)


def _render_skill_targets(items: list[dict[str, Any]], *, color: bool) -> str:
    rows = [
        [
            str(item.get("agent", "")),
            str(item.get("status", "")),
            str(item.get("path", "")),
        ]
        for item in items
    ]
    return render_table(["AGENT", "STATUS", "PATH"], rows, color=color)


def render_human(payload: dict[str, Any], *, color: bool = False) -> str:
    """Format a CLI command payload for human readers."""
    if "version" in payload and "metrics" not in payload and set(payload) <= {
        "ok", "version", "python", "platform", "storage_backend", "server_version", "compatible",
    }:
        return _render_version(payload, color=color)

    if "home_writable" in payload and "warnings" in payload:
        return _render_doctor(payload, color=color)

    if "skill_targets" in payload and isinstance(payload["skill_targets"], list):
        return _render_skill_targets(payload["skill_targets"], color=color)

    if "contexts" in payload and isinstance(payload["contexts"], list):
        return _render_contexts(payload, color=color)

    if "context" in payload and isinstance(payload["context"], dict):
        return "\n".join(
            f"{_style(str(k) + ':', _DIM, color=color)} {v}"
            for k, v in payload["context"].items()
        )

    kb_items = payload.get("collections") if isinstance(payload.get("collections"), list) else payload.get("kbs")
    if isinstance(kb_items, list):
        return _render_kbs(kb_items, color=color)

    if "documents" in payload and isinstance(payload["documents"], list):
        return _render_documents(payload, color=color)

    if "versions" in payload and isinstance(payload["versions"], list):
        return _render_versions(payload, color=color)

    if "hits" in payload or ("results" in payload and isinstance(payload["results"], list)):
        return _render_search(payload, color=color)

    if {"added", "updated"} <= set(payload) or "pulled" in payload:
        return _render_sync(payload, color=color)

    lines = []
    for key, value in payload.items():
        if key == "ok":
            continue
        rendered = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
        lines.append(f"{_style(key + ':', _DIM, color=color)} {rendered}")
    return "\n".join(lines)


def format_error(code: str, message: str, *, color: bool = False, hint: str = "") -> str:
    """Format a CLI error line (always preserving the `error: <code>: <message>` contract)."""
    prefix = _style("error:", _BOLD + _RED, color=color)
    lines = [f"{prefix} {code}: {message}"]
    if hint:
        lines.append(f"{_style('hint:', _BOLD + _CYAN, color=color)} {hint}")
    return "\n".join(lines) + "\n"
