"""Install, inspect, and uninstall the DeltaRAG Agent Skill (SKILL.md)."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Any

from deltarag import __version__
from deltarag.cli.errors import CliError

SKILL_NAME = "deltarag"

AGENT_CHOICES = ("agents", "claude", "codex", "cursor", "antigravity", "agy", "all")

_USER_TARGETS: dict[str, tuple[str, ...]] = {
    "agents": (".agents", "skills"),
    "claude": (".claude", "skills"),
    "codex": (".codex", "skills"),
    "cursor": (".cursor", "skills"),
    "antigravity": (".gemini", "antigravity", "skills"),
}

_PROJECT_TARGETS: dict[str, tuple[str, ...]] = {
    "agents": (".agents", "skills"),
    "claude": (".claude", "skills"),
    "codex": (".codex", "skills"),
    "cursor": (".cursor", "skills"),
    "antigravity": (".agent", "skills"),
}


def render_skill_markdown() -> str:
    """Return the canonical SKILL.md content for AI coding agents."""
    return f"""---
name: deltarag
description: >-
  Use the DeltaRAG Studio CLI (`deltarag`) to manage versioned multimodal
  knowledge bases, sync local folders, inspect document history/diffs, and run
  bitemporal citation-backed searches. Trigger when the user wants to index,
  sync, search, compare revisions, or diagnose a local or remote DeltaRAG
  Studio instance.
metadata:
  package: deltarag
  version: "{__version__}"
  homepage: "https://deltropy.com/product/deltarag"
  repository: "https://github.com/Deltropy/DeltaRAG-Studio"
---

# DeltaRAG CLI Skill

Use `deltarag` to work with local or remote DeltaRAG Studio knowledge bases
without leaving the terminal. Prefer `--json` whenever you need to parse output
programmatically.

## Quick Orientation

1. Inspect the active context and health first:
   ```sh
   deltarag whoami --json
   deltarag doctor --json
   ```
2. Switch between local and remote workspaces with named contexts:
   ```sh
   deltarag ctx ls
   deltarag ctx create prod --host https://studio.deltropy.com
   deltarag ctx use prod
   deltarag login --device
   ```
   Use `--host <url>` for one-shot remote calls without changing the active
   context. Never pass secrets in command history when `DELTARAG_API_KEY` or
   browser/device login is available.

## Core Workflows

### Knowledge Bases & Directory Sync
```sh
deltarag kb ls --json
deltarag kb create docs --description "Product specs"
deltarag sync ./docs --kb docs --dry-run --json
deltarag sync ./docs --kb docs --json
```
- Set `DELTARAG_KB=docs` to avoid repeating `--kb` across commands.
- Always preview destructive syncs (`--prune`) with `--dry-run` before passing `-y`.

### Versioned Documents, History & Diff
```sh
deltarag doc ls --kb docs --json
deltarag doc add ./spec.md --kb docs --upsert --json
deltarag doc get spec.md --kb docs --version 2 --json
deltarag doc history spec.md --kb docs --json
deltarag doc diff spec.md --kb docs --from 1 --to 2 --json
deltarag doc restore spec.md --kb docs --version 1 -y --json
```

### Bitemporal Search
```sh
deltarag search "retention window" --kb docs -k 5 --json
deltarag search "retention window" --kb docs --at-time 2026-06-30T00:00:00Z --json
deltarag search "retention window" --kb docs --at-time 2026-06-30T00:00:00Z --as-known-at 2026-07-01T00:00:00Z --json
```

### Local Studio & MCP Integration
```sh
deltarag serve --no-browser --port 8000
deltarag mcp --print-config --json
```

## Exit Codes & Error Handling

When `--json` is set, failures print `error: <code>: <message>` to `stderr`
and `{{"ok": false, "error": {{"code": "...", "message": "..."}}}}` to `stdout`.

| Code | Name | Meaning |
| ---: | :--- | :--- |
| `0` | ok | Command succeeded |
| `1` | `invalid_argument` | Bad flags, missing required confirmation, or invalid input |
| `2` | `not_found` | Context, knowledge base, or document does not exist |
| `3` | `conflict` | Duplicate name or `--expect-version` mismatch |
| `4` | `unauthorized` | Missing or expired credential — run `deltarag login` |
| `5` | `forbidden` | Insufficient workspace role/scope |
| `6` | `unavailable` | Local port busy or remote server unreachable |
| `7` | `partial` | Directory sync wrote files but a commit was not confirmed |
| `8` | `incompatible` | Client/server or schema version mismatch |
"""


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _normalize_agent(agent: str) -> str:
    return "antigravity" if agent == "agy" else agent


def _resolve_targets(
    *,
    agent: str,
    project: bool,
    custom_dir: str,
    home: Path | None = None,
    cwd: Path | None = None,
) -> list[tuple[str, Path]]:
    if custom_dir:
        base = Path(custom_dir).expanduser().resolve()
        return [("custom", base / SKILL_NAME / "SKILL.md")]

    base_root = (cwd or Path.cwd()).resolve() if project else (home or Path.home()).resolve()
    table = _PROJECT_TARGETS if project else _USER_TARGETS
    normalized = _normalize_agent(agent)
    if normalized == "all":
        names = list(table.keys())
    elif normalized in table:
        names = [normalized]
    else:
        raise CliError("invalid_argument", f"Unknown agent target: {agent}.")
    return [(name, base_root.joinpath(*table[name], SKILL_NAME, "SKILL.md")) for name in names]


def _install_one(path: Path, content: str) -> str:
    if path.is_file():
        try:
            existing = path.read_text(encoding="utf-8")
        except OSError:
            existing = ""
        if existing == content:
            return "unchanged"
        status = "updated"
    else:
        status = "installed"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)
    return status


def _uninstall_one(path: Path) -> str:
    if not path.is_file():
        return "not_installed"
    path.unlink()
    try:
        path.parent.rmdir()
    except OSError:
        pass
    return "removed"


def _status_one(path: Path, content: str) -> str:
    if not path.is_file():
        return "not_installed"
    try:
        existing = path.read_text(encoding="utf-8")
    except OSError:
        return "unreadable"
    return "installed" if existing == content else "outdated"


def run_skill(args: argparse.Namespace) -> dict[str, Any]:
    action = getattr(args, "skill_command", "")
    content = render_skill_markdown()

    if action in {"show", "print"}:
        return {
            "ok": True,
            "name": SKILL_NAME,
            "version": __version__,
            "sha256": _digest(content),
            "content": content,
        }

    agent = getattr(args, "agent", "agents") or "agents"
    project = bool(getattr(args, "project", False))
    custom_dir = (getattr(args, "dir", "") or "").strip()

    if action == "install":
        targets = _resolve_targets(agent=agent, project=project, custom_dir=custom_dir)
        rows = [
            {"agent": name, "status": _install_one(path, content), "path": str(path)}
            for name, path in targets
        ]
        return {"ok": True, "action": "install", "version": __version__, "skill_targets": rows}

    if action in {"uninstall", "rm"}:
        targets = _resolve_targets(agent=agent, project=project, custom_dir=custom_dir)
        rows = [
            {"agent": name, "status": _uninstall_one(path), "path": str(path)}
            for name, path in targets
        ]
        return {"ok": True, "action": "uninstall", "skill_targets": rows}

    if action in {"status", "list", "ls"}:
        check_agent = "all" if not getattr(args, "agent", "") and not custom_dir else agent
        targets = _resolve_targets(agent=check_agent, project=project, custom_dir=custom_dir)
        rows = [
            {"agent": name, "status": _status_one(path, content), "path": str(path)}
            for name, path in targets
        ]
        return {"ok": True, "action": "status", "version": __version__, "skill_targets": rows}

    raise CliError("invalid_argument", f"Unknown skill command: {action}.")
