"""Phase-1 commands: context, whoami, doctor, serve, and version."""

from __future__ import annotations

import argparse
import asyncio
import difflib
import json
import os
import platform
import re
import sqlite3
import sys
import urllib.error
import urllib.request
from typing import Any

from deltarag import __version__
from deltarag.cli.completion import SUPPORTED_SHELLS, generate_completion
from deltarag.cli.context import (
    OFFICIAL_CLOUD_HOST,
    data_dir,
    database_path,
    home_root,
    load_store,
    public_record,
    resolve,
    save_store,
    validate_name,
    validate_remote_host,
)
from deltarag.cli.errors import CliError
from deltarag.cli.http import build_request
from deltarag.cli.skill import AGENT_CHOICES, run_skill
from deltarag.cli.ui import color_enabled, format_error, render_human
from deltarag.storage.migrations import LATEST_SCHEMA_VERSION

_INVALID_CHOICE_RE = re.compile(r"invalid choice: '([^']+)' \(choose from ([^)]+)\)")
_ALIAS_MAP = {"ctx": "context", "ls": "list", "rm": "delete"}

_TOP_EPILOG = """examples:
  deltarag                                Start local DeltaRAG Studio in the browser
  deltarag kb create docs                 Create a local knowledge base
  deltarag sync ./notes --kb docs         Sync a folder into a knowledge base
  deltarag search "pricing" --kb docs     Search with versioned citations
  deltarag login                          Sign in to DeltaRAG Studio Cloud
  deltarag doctor                         Diagnose local storage, config, and credentials
  deltarag skill install                  Install the DeltaRAG Agent Skill (SKILL.md)
  deltarag completion zsh                 Generate Zsh shell completions

more help:
  deltarag -v                             Print client version
  deltarag man <command> [subcommand]     Show detailed help for one command"""


class _HelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Clean help layout matching modern CLIs (grouped epilog, concise metavar)."""

    def _format_action(self, action: argparse.Action) -> str:
        if isinstance(action, argparse._SubParsersAction):
            parts = []
            for subaction in self._iter_indented_subactions(action):
                parts.append(self._format_action(subaction))
            return self._join_parts(parts)
        return super()._format_action(action)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        match = _INVALID_CHOICE_RE.search(message)
        if match:
            bad = match.group(1)
            choices = [item.strip().strip("'\"") for item in match.group(2).split(",")]
            suggestions = difflib.get_close_matches(bad, choices, n=1, cutoff=0.55)
            if suggestions:
                message = f"unknown command '{bad}'. Did you mean '{suggestions[0]}'?"
        raise CliError("invalid_argument", message)


def _parser() -> _Parser:
    default_kb = os.environ.get("DELTARAG_KB", "")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--context", default="", help="Named local or remote context to target.")
    common.add_argument("--host", dest="remote_host", default="", help="One-shot remote Studio URL.")
    common.add_argument(
        "--allow-version-skew",
        action="store_true",
        help="Continue when client and remote server minor versions differ.",
    )
    common.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    common.add_argument("-q", "--quiet", action="store_true", help="Suppress non-error output.")
    common.add_argument("--no-color", action="store_true", help="Disable ANSI colors (also respects NO_COLOR).")

    flags = argparse.ArgumentParser(add_help=False)
    flags.add_argument("--context", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    flags.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    flags.add_argument("-q", "--quiet", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    flags.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    remote = argparse.ArgumentParser(add_help=False, parents=[flags])
    remote.add_argument("--host", dest="remote_host", default=argparse.SUPPRESS, help=argparse.SUPPRESS)

    parser = _Parser(
        prog="deltarag",
        parents=[common],
        formatter_class=_HelpFormatter,
        description="DeltaRAG Studio command line — versioned multimodal knowledge engine.",
        epilog=_TOP_EPILOG,
    )
    parser.set_defaults(command="")
    commands = parser.add_subparsers(
        title="commands",
        dest="command",
        metavar="<command>",
        parser_class=_Parser,
    )

    context = commands.add_parser(
        "context",
        aliases=["ctx"],
        parents=[flags],
        formatter_class=_HelpFormatter,
        help="List and switch local or remote contexts (alias: ctx).",
    )
    actions = context.add_subparsers(
        title="subcommands", dest="context_command", metavar="<subcommand>", required=True, parser_class=_Parser
    )
    actions.add_parser("list", aliases=["ls"], parents=[flags], help="List configured contexts (alias: ls).")
    use = actions.add_parser("use", parents=[flags], help="Set the active default context.")
    use.add_argument("name", help="Context name.")
    show = actions.add_parser("show", parents=[flags], help="Show details for the active or named context.")
    show.add_argument("name", nargs="?", help="Optional context name.")
    create = actions.add_parser("create", parents=[flags], help="Create a new local or remote context.")
    create.add_argument("name", help="Context name.")
    create.add_argument("--home", default="", help="Local data directory for a local context.")
    create.add_argument("--host", dest="create_host", default="", help="Studio URL for a remote context.")
    delete = actions.add_parser("delete", aliases=["rm"], parents=[flags], help="Delete a context (alias: rm).")
    delete.add_argument("name", help="Context name.")
    delete.add_argument("--delete-data", action="store_true", help="Also remove the local data directory.")
    delete.add_argument("-y", "--yes", action="store_true", help="Confirm destructive deletion.")

    commands.add_parser("whoami", parents=[remote], help="Show the active context, engine profile, and key prefix.")
    login = commands.add_parser(
        "login",
        parents=[remote],
        help=f"Sign in to DeltaRAG Studio ({OFFICIAL_CLOUD_HOST}) or a --host.",
    )
    login.add_argument("--api-key", default="", help="Store an explicit dr_ API key non-interactively.")
    login.add_argument(
        "--device", action="store_true",
        help="Sign in with a device code when the browser cannot call back to this machine.",
    )
    commands.add_parser("logout", parents=[remote], help="Forget the saved key and revoke it when the server answers.")
    _add_library_commands(commands, flags, default_kb=default_kb)
    commands.add_parser("doctor", parents=[remote], help="Check local storage, config, credentials, or remote health.")
    mcp = commands.add_parser("mcp", parents=[flags], help="Serve the local MCP endpoint over stdio.")
    mcp.add_argument("--print-config", action="store_true", help="Print MCP client configuration snippet.")
    commands.add_parser("version", parents=[remote], help="Print the client version and optional remote server version.")
    manual = commands.add_parser("man", parents=[flags], help="Show detailed help for any command.")
    manual.add_argument("topic", nargs="*", help="Command path, e.g. `doc add`.")
    guide = commands.add_parser("help", parents=[flags], help="Alias for `man`.")
    guide.add_argument("topic", nargs="*", help="Command path, e.g. `doc add`.")
    comp = commands.add_parser(
        "completion",
        parents=[flags],
        help="Generate shell completion script (bash, zsh, fish, powershell).",
    )
    comp.add_argument("shell", choices=SUPPORTED_SHELLS, help="Target shell.")
    skill = commands.add_parser(
        "skill",
        parents=[flags],
        formatter_class=_HelpFormatter,
        help="Install, inspect, or uninstall the DeltaRAG Agent Skill (SKILL.md).",
    )
    skill_actions = skill.add_subparsers(
        title="subcommands", dest="skill_command", metavar="<subcommand>", required=True, parser_class=_Parser
    )
    skill_install = skill_actions.add_parser("install", parents=[flags], help="Install SKILL.md for an AI coding agent.")
    skill_install.add_argument(
        "--agent",
        choices=AGENT_CHOICES,
        default="agents",
        help="Target agent directory (default: agents -> ~/.agents/skills; or claude, codex, cursor, antigravity, agy, all).",
    )
    skill_install.add_argument("--project", action="store_true", help="Install into the current project directory instead of $HOME.")
    skill_install.add_argument("--dir", default="", help="Install into a custom skills root directory.")
    skill_uninstall = skill_actions.add_parser(
        "uninstall", aliases=["rm"], parents=[flags], help="Remove installed SKILL.md (alias: rm)."
    )
    skill_uninstall.add_argument("--agent", choices=AGENT_CHOICES, default="agents", help="Target agent directory.")
    skill_uninstall.add_argument("--project", action="store_true", help="Remove from the current project directory.")
    skill_uninstall.add_argument("--dir", default="", help="Remove from a custom skills root directory.")
    skill_status = skill_actions.add_parser(
        "status", aliases=["list", "ls"], parents=[flags], help="Show installation status across agent directories (aliases: list, ls)."
    )
    skill_status.add_argument("--agent", choices=AGENT_CHOICES, default="", help="Optional single agent to inspect.")
    skill_status.add_argument("--project", action="store_true", help="Check the current project directory.")
    skill_status.add_argument("--dir", default="", help="Check a custom skills root directory.")
    skill_actions.add_parser("show", aliases=["print"], parents=[flags], help="Print the built-in SKILL.md content (alias: print).")
    evaluated = commands.add_parser("eval", parents=[remote], help="Score a local corpus and write a receipt.")
    evaluated.add_argument("corpus", help="Path to corpus directory or manifest.")
    evaluated.add_argument("questions", help="Path to evaluation questions JSONL.")
    evaluated.add_argument("--output", default="deltarag-eval.json", help="Output receipt JSON path.")
    evaluated.add_argument("--keep-home", default="", help="Persist evaluation database in this directory.")
    evaluated.add_argument("--keep-collection", default="", help="Keep the named evaluation collection.")
    evaluated.add_argument("-k", "--top-k", type=int, default=5, help="Maximum hits per query.")
    evaluated.add_argument("--seed", default="", help="Optional deterministic seed.")
    serve = commands.add_parser("serve", parents=[flags], help="Start local DeltaRAG Studio.")
    serve.add_argument("--host", dest="listen_host", default="", help="Local listen address (default: 127.0.0.1).")
    serve.add_argument(
        "--port", "-p", type=int, default=0,
        help="Local listen port. Overrides the config file.",
    )
    serve.add_argument("--no-browser", action="store_true", help="Do not open a browser window automatically.")
    serve.add_argument("--home", default="", help="Override DELTARAG_HOME for this process.")
    return parser


def _add_library_commands(
    commands: argparse._SubParsersAction,
    flags: argparse.ArgumentParser,
    *,
    default_kb: str = "",
) -> None:
    kb = commands.add_parser(
        "kb",
        parents=[flags],
        formatter_class=_HelpFormatter,
        help="Create, inspect, and manage knowledge bases.",
    )
    kb_actions = kb.add_subparsers(
        title="subcommands", dest="library_command", metavar="<subcommand>", required=True, parser_class=_Parser
    )
    kb_actions.add_parser("list", aliases=["ls"], parents=[flags], help="List knowledge bases (alias: ls).")
    created = kb_actions.add_parser("create", parents=[flags], help="Create a knowledge base.")
    created.add_argument("name", help="Knowledge base name.")
    created.add_argument("--description", default="", help="Optional description.")
    fetched = kb_actions.add_parser("get", parents=[flags], help="Show details for a knowledge base.")
    fetched.add_argument("name", help="Knowledge base name.")
    updated = kb_actions.add_parser("update", parents=[flags], help="Update description or rename a knowledge base.")
    updated.add_argument("name", help="Current knowledge base name.")
    updated.add_argument("--description", default=None, help="New description.")
    updated.add_argument("--rename", default="", help="New knowledge base name.")
    deleted = kb_actions.add_parser("delete", aliases=["rm"], parents=[flags], help="Delete a knowledge base (alias: rm).")
    deleted.add_argument("name", help="Knowledge base name.")
    deleted.add_argument("-y", "--yes", action="store_true", help="Confirm deletion.")

    doc = commands.add_parser(
        "doc",
        parents=[flags],
        formatter_class=_HelpFormatter,
        help="Read, write, diff, and restore versioned documents.",
    )
    doc_scope = argparse.ArgumentParser(add_help=False)
    doc_scope.add_argument("--kb", default=default_kb, help="Knowledge base name (or set DELTARAG_KB).")
    doc_parents = [flags, doc_scope]
    doc_actions = doc.add_subparsers(
        title="subcommands", dest="library_command", metavar="<subcommand>", required=True, parser_class=_Parser
    )
    listed = doc_actions.add_parser("list", aliases=["ls"], parents=doc_parents, help="List documents (alias: ls).")
    listed.add_argument("--include-deleted", action="store_true", help="Include soft-deleted documents.")
    listed.add_argument("--limit", type=int, default=100, help="Maximum rows to return.")
    listed.add_argument("--offset", type=int, default=0, help="Pagination offset.")
    got = doc_actions.add_parser("get", parents=doc_parents, help="Read a document or a specific revision.")
    got.add_argument("external_id", help="Document external ID.")
    got.add_argument("--version", type=int, default=0, help="Optional revision number.")
    added = doc_actions.add_parser("add", parents=doc_parents, help="Add a file as a new document.")
    added.add_argument("file", help="Path to source file.")
    added.add_argument("--external-id", default="", help="Custom document external ID.")
    added.add_argument("--upsert", action="store_true", help="Create a new revision if the document already exists.")
    changed = doc_actions.add_parser("update", parents=doc_parents, help="Create a new revision from a file or text.")
    changed.add_argument("external_id", help="Document external ID.")
    changed.add_argument("--file", default="", help="Path to replacement file.")
    changed.add_argument("--text", default="", help="Inline Markdown/text replacement.")
    changed.add_argument("--expect-version", type=int, default=0, help="Require current version match (optimistic concurrency).")
    removed = doc_actions.add_parser("delete", aliases=["rm"], parents=doc_parents, help="Delete or purge a document (alias: rm).")
    removed.add_argument("external_id", help="Document external ID.")
    removed.add_argument("--purge", action="store_true", help="Permanently purge all revisions.")
    removed.add_argument("-y", "--yes", action="store_true", help="Confirm permanent purge.")
    history = doc_actions.add_parser("history", parents=doc_parents, help="List revision history for a document.")
    history.add_argument("external_id", help="Document external ID.")
    compared = doc_actions.add_parser("diff", parents=doc_parents, help="Compare two revisions of a document.")
    compared.add_argument("external_id", help="Document external ID.")
    compared.add_argument("--from", dest="from_version", type=int, default=None, help="Base revision number.")
    compared.add_argument("--to", dest="to_version", type=int, default=None, help="Target revision number.")
    restored = doc_actions.add_parser("restore", parents=doc_parents, help="Restore an earlier revision as the latest.")
    restored.add_argument("external_id", help="Document external ID.")
    restored.add_argument("--version", type=int, required=True, help="Revision number to restore.")
    restored.add_argument("-y", "--yes", action="store_true", help="Confirm restore.")

    search = commands.add_parser("search", parents=[flags], help="Search the active context with bitemporal filters.")
    search.add_argument("query", help="Search query string.")
    search.add_argument("--kb", default=default_kb, help="Knowledge base name (or set DELTARAG_KB).")
    search.add_argument("-k", "--top-k", type=int, default=5, help="Maximum hits to return.")
    search.add_argument("--version", type=int, default=0, help="Filter to a specific document version.")
    search.add_argument("--lineage", default="", help="Filter to a specific document lineage ID.")
    search.add_argument("--at-time", default="", help="Query valid-time snapshot (ISO-8601).")
    search.add_argument("--as-known-at", default="", help="Query transaction-time snapshot (ISO-8601).")

    sync = commands.add_parser("sync", parents=[flags], help="Sync a local directory with a knowledge base.")
    sync.add_argument("path", nargs="?", default=".", help="Directory to sync (default: current directory).")
    sync.add_argument("--kb", default=default_kb, help="Knowledge base name (or set DELTARAG_KB).")
    sync.add_argument("--prune", action="store_true", help="Delete remote/KB documents missing locally.")
    sync.add_argument("--pull", action="store_true", help="Pull stored original files back to the directory.")
    sync.add_argument("--dry-run", action="store_true", help="Preview changes without modifying anything.")
    sync.add_argument("-y", "--yes", action="store_true", help="Confirm destructive sync operations.")


def _emit(payload: dict[str, Any], *, as_json: bool, quiet: bool, no_color: bool = False) -> int:
    if as_json:
        sys.stdout.write(json.dumps(payload) + "\n")
    elif not quiet:
        sys.stdout.write(render_human(payload, color=color_enabled(sys.stdout, no_color=no_color)) + "\n")
    return 0


def _human(payload: dict[str, Any]) -> str:
    return render_human(payload, color=False)


def _error_hint(exc: CliError) -> str:
    if exc.code == "unauthorized":
        return "Run `deltarag login` or set DELTARAG_API_KEY."
    if exc.code == "unavailable":
        return "Check that the target Studio server is running and reachable."
    return ""


def _fail(exc: CliError, *, as_json: bool, no_color: bool = False) -> int:
    sys.stderr.write(
        format_error(
            exc.code,
            exc.message,
            color=color_enabled(sys.stderr, no_color=no_color),
            hint="" if as_json else _error_hint(exc),
        )
    )
    if as_json:
        body = {"ok": False, "error": {"code": exc.code, "message": exc.message}}
        sys.stdout.write(json.dumps(body) + "\n")
    return exc.exit_code


def _local_profile() -> dict[str, str]:
    from deltarag.config import load_config

    cfg = load_config(apply_demo_lockdown=False)
    return {
        "parser": cfg.parser.backend,
        "embedding_provider": cfg.models.embedding.provider,
        "embedding_model": cfg.models.embedding.model,
    }


def _remote_health(host: str) -> dict[str, Any]:
    url = host.rstrip("/") + "/api/v1/system/health"
    try:
        with urllib.request.urlopen(build_request(url, method="GET"), timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
        raise CliError("unavailable", "The remote service did not answer /api/v1/system/health.") from exc
    if not isinstance(payload, dict) or not str(payload.get("version") or ""):
        raise CliError("incompatible", "The remote health response has no version.")
    return {"status": payload.get("status", ""), "version": payload["version"]}


def _remote_api_key(host: str) -> str:
    from deltarag.cli.credentials import load_key

    env_key = os.environ.get("DELTARAG_API_KEY", "").strip()
    return env_key or load_key(host)


def _key_prefix(key: str = "") -> str:
    if len(key) < 8:
        return ""
    return key[:4] + "…"


def _whoami(name: str, record: dict) -> dict[str, Any]:
    if record["kind"] == "remote":
        health = _remote_health(str(record["host"]))
        key = _remote_api_key(str(record["host"]))
        return {
            "ok": True,
            "context": name,
            "kind": "remote",
            "host": record["host"],
            "server_version": health["version"],
            "authenticated": bool(_key_prefix(key)),
            "key_prefix": _key_prefix(key),
        }
    profile = _local_profile()
    payload = {
        "ok": True,
        "context": name or "local",
        "kind": "local",
        "data_dir": str(data_dir(record)),
        "version": __version__,
        **profile,
    }
    cloud_key = _remote_api_key(OFFICIAL_CLOUD_HOST)
    if cloud_key:
        payload["cloud_host"] = OFFICIAL_CLOUD_HOST
        payload["cloud_key_prefix"] = _key_prefix(cloud_key)
    return payload


def _schema_version(path) -> int:
    if not path.is_file():
        raise CliError("invalid_argument", "The local database has not been created. Run deltarag serve once.")
    try:
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            row = connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise CliError("invalid_argument", "The local database has no migration history.") from exc
    version = int(row[0] or 0) if row else 0
    if version > LATEST_SCHEMA_VERSION:
        raise CliError(
            "incompatible",
            f"The local database schema is {version}; this package expects {LATEST_SCHEMA_VERSION}.",
        )
    if version != LATEST_SCHEMA_VERSION:
        raise CliError(
            "invalid_argument",
            f"The local database schema is {version}; this package expects {LATEST_SCHEMA_VERSION}. Run deltarag serve once.",
        )
    return version


def _doctor(name: str, record: dict) -> dict[str, Any]:
    root = home_root()
    writable = os.access(root if root.exists() else root.parent, os.W_OK)
    if not writable:
        raise CliError("invalid_argument", "The DeltaRAG home directory is not writable.")
    from deltarag.config import discover_config_file
    from deltarag.interfaces.api import resolve_studio_dist

    found = discover_config_file()
    report: dict[str, Any] = {
        "ok": True,
        "version": __version__,
        "python": sys.version.split()[0],
        "context": name or "local",
        "kind": record["kind"],
        "home_writable": True,
        "studio": resolve_studio_dist() is not None,
        "config_file": str(found) if found else "",
    }
    if record["kind"] == "local":
        profile = _local_profile()
        report.update(profile)
        report["data_dir"] = str(data_dir(record))
        report["schema_version"] = _schema_version(database_path(record))
        report["schema_expected"] = LATEST_SCHEMA_VERSION
        report["warnings"] = _local_warnings(record)
    else:
        report["host"] = record["host"]
        report["remote"] = _remote_health(str(record["host"]))
        report["warnings"] = _credential_warnings()
    return report


def _credential_warnings() -> list[str]:
    from deltarag.cli.credentials import (
        credential_file_has_broad_access,
        keychain_available,
        using_file_store,
    )

    warnings: list[str] = []
    if using_file_store() and not keychain_available():
        warnings.append("API keys are stored in a local file because the system keychain is unavailable.")
    elif using_file_store():
        warnings.append("A local credential file is present. The system keychain is checked first.")
    if credential_file_has_broad_access():
        warnings.append("The credential file is readable by users other than the owner.")
    return warnings


def _local_warnings(record: dict) -> list[str]:
    root = data_dir(record)
    warnings = [
        "deltarag serve is for this machine. Publishing its port, including an SSH tunnel, exposes the local owner.",
        *_credential_warnings(),
    ]
    sync_dir = root / "sync"
    git_dir = root / "git" / "default"
    if sync_dir.is_dir():
        for manifest in sorted(sync_dir.glob("*.json")):
            if (git_dir / f"{manifest.stem}.git" / "HEAD").is_file():
                warnings.append(
                    f"{manifest.stem} has both a directory sync and a Git mirror. They are not merged."
                )
    if database_path(record).is_file():
        warnings.append(
            "Back up this home while no command is writing, or use SQLite's online backup API."
        )
    pid_file = root / "serve.pid"
    if pid_file.is_file():
        try:
            other = int(pid_file.read_text(encoding="utf-8").strip())
        except ValueError:
            other = 0
        if other and other != os.getpid():
            try:
                os.kill(other, 0)
            except OSError:
                other = 0
            if other:
                warnings.append("Another process is serving this database.")
    return warnings


def _create(args: argparse.Namespace) -> dict[str, Any]:
    name = validate_name(args.name)
    home = args.home.strip()
    host = args.create_host.strip()
    if bool(home) == bool(host):
        raise CliError("invalid_argument", "Pass either --home or --host.")
    store = load_store()
    if name in store["contexts"]:
        raise CliError("conflict", f"Context {name} already exists.")
    if host:
        store["contexts"][name] = {"kind": "remote", "host": validate_remote_host(host)}
    else:
        path = data_dir({"home": home}).resolve()
        store["contexts"][name] = {"kind": "local", "home": str(path)}
    save_store(store)
    return {"ok": True, "context": public_record(name, store["contexts"][name], current=store["current"])}


def _delete(args: argparse.Namespace) -> dict[str, Any]:
    name = validate_name(args.name)
    if name == "local":
        raise CliError("invalid_argument", "The local context cannot be deleted.")
    store = load_store()
    record = store["contexts"].get(name)
    if not isinstance(record, dict):
        raise CliError("not_found", f"Context {name} does not exist.")
    if args.delete_data and not args.yes:
        raise CliError("invalid_argument", "Deleting context data requires --yes.")
    if args.delete_data:
        if record.get("kind") != "local":
            raise CliError("invalid_argument", "A remote context has no local data to delete.")
        target = data_dir(record).resolve()
        root = home_root().resolve()
        if target == root or root.is_relative_to(target):
            raise CliError("invalid_argument", "Refusing to delete the directory that stores contexts.")
        if target.exists():
            import shutil

            shutil.rmtree(target)
    del store["contexts"][name]
    if store["current"] == name:
        store["current"] = "local"
    save_store(store)
    return {"ok": True, "deleted": name, "current": store["current"]}


def _context(args: argparse.Namespace) -> dict[str, Any]:
    action = args.context_command
    store = load_store()
    if action == "list":
        items = [
            public_record(name, record, current=store["current"])
            for name, record in store["contexts"].items()
            if isinstance(record, dict)
        ]
        return {"ok": True, "current": store["current"], "contexts": items}
    if action == "show":
        name = args.name or store["current"]
        record = store["contexts"].get(name)
        if not isinstance(record, dict):
            raise CliError("not_found", f"Context {name} does not exist.")
        return {"ok": True, "context": public_record(name, record, current=store["current"])}
    if action == "use":
        validate_name(args.name)
        if args.name not in store["contexts"]:
            raise CliError("not_found", f"Context {args.name} does not exist.")
        store["current"] = args.name
        save_store(store)
        return {"ok": True, "current": args.name}
    if action == "create":
        return _create(args)
    if action == "delete":
        return _delete(args)
    raise CliError("invalid_argument", "Unknown context command.")


def _version_report(args: argparse.Namespace) -> dict[str, Any]:
    from deltarag.cli.credentials import login_host
    from deltarag.cli.versioning import versions_compatible

    payload: dict[str, Any] = {"ok": True, "version": __version__}
    if args.json:
        payload["python"] = sys.version.split()[0]
        payload["platform"] = platform.platform()
        payload["storage_backend"] = _storage_capability()
    host = getattr(args, "remote_host", "") or ""
    if host:
        normalized = login_host(host)
        health = _remote_health(normalized)
        payload["server_version"] = health["version"]
        payload["compatible"] = versions_compatible(__version__, health["version"])
    return payload


def _storage_capability() -> str:
    from deltarag.config import load_config

    try:
        return load_config(apply_demo_lockdown=False).storage.backend
    except (OSError, ValueError):
        return "sqlite"


def _login_host(record: dict) -> str:
    """Official cloud unless this command names a remote context or --host."""
    from deltarag.cli.credentials import login_host

    if record.get("kind") == "remote":
        return login_host(str(record["host"]))
    return OFFICIAL_CLOUD_HOST


def _login(name: str, record: dict, args: argparse.Namespace) -> dict[str, Any]:
    from deltarag.cli.credentials import save_key
    from deltarag.engine.api_keys import looks_like_api_key

    host = _login_host(record)
    context_name = name if record.get("kind") == "remote" else ""
    key = (args.api_key or os.environ.get("DELTARAG_API_KEY") or "").strip()
    if not key:
        if args.device:
            from deltarag.cli.oauth import device_login

            return device_login(host)
        if not sys.stdin.isatty():
            raise CliError(
                "invalid_argument",
                "Browser login needs a terminal. Pass --api-key or --device, or set DELTARAG_API_KEY.",
            )
        from deltarag.cli.oauth import browser_login

        return browser_login(host)
    if not looks_like_api_key(key):
        raise CliError("invalid_argument", "An API key starts with dr_.")
    _remote_health(host)
    save_key(host, key)
    return {"ok": True, "context": context_name, "host": host, "key_prefix": _key_prefix(key)}


def _logout(record: dict) -> dict[str, Any]:
    from deltarag.cli.credentials import delete_key

    host = _login_host(record)
    from deltarag.cli.credentials import load_key

    key = os.environ.get("DELTARAG_API_KEY", "").strip() or load_key(host)
    server_revoked = _revoke_remote(host, key) if key else False
    delete_key(host)
    return {"ok": True, "host": host, "server_revoked": server_revoked}


def _revoke_remote(host: str, key: str) -> bool:
    from deltarag.cli.remote import RemoteClient

    try:
        RemoteClient(host, key).call("POST", "/api/v1/oauth/cli/revoke")
    except CliError as exc:
        if exc.code in {"unauthorized", "not_found", "unavailable"}:
            return False
        raise
    return True


def _mcp_config(record: dict) -> dict[str, Any]:
    if record["kind"] == "remote":
        return {
            "ok": True,
            "transport": "http",
            "url": str(record["host"]).rstrip("/") + "/mcp",
            "note": (
                "Set DELTARAG_API_KEY in the client from the saved credential. "
                "This output does not include the key."
            ),
        }
    return {"ok": True, "transport": "stdio", "command": "deltarag", "args": ["mcp"]}


def _serve(args: argparse.Namespace) -> int:
    if getattr(args, "remote_host", ""):
        raise CliError("invalid_argument", "serve starts the local process. Use serve --host as the listen address.")
    store = load_store()
    chosen = args.context or os.environ.get("DELTARAG_CONTEXT", "") or store["current"]
    record = store["contexts"].get(chosen)
    if not isinstance(record, dict):
        raise CliError("not_found", f"Context {chosen} does not exist.")
    if record.get("kind") == "remote":
        raise CliError("invalid_argument", "The current context is remote. Switch to a local context before serve.")
    from deltarag.quickstart import serve_process

    serve_process(
        listen_host=args.listen_host, port=args.port, no_browser=args.no_browser, home=args.home,
    )
    return 0


def _child_parser(parser: argparse.ArgumentParser, name: str) -> argparse.ArgumentParser | None:
    if parser._subparsers is None:
        return None
    for action in parser._subparsers._group_actions:
        found = action.choices.get(name) if isinstance(action, argparse._SubParsersAction) else None
        if isinstance(found, argparse.ArgumentParser):
            return found
    return None


def _manual(parser: argparse.ArgumentParser, topic: list[str]) -> str:
    current = parser
    for name in topic:
        found = _child_parser(current, name)
        if found is None:
            choices: list[str] = []
            if current._subparsers is not None:
                for group in current._subparsers._group_actions:
                    if isinstance(group, argparse._SubParsersAction):
                        choices.extend(group.choices.keys())
            suggestion = difflib.get_close_matches(name, choices, n=1, cutoff=0.55)
            hint = f" Did you mean '{suggestion[0]}'?" if suggestion else ""
            raise CliError("invalid_argument", f"Unknown command {name}.{hint}")
        current = found
    return current.format_help()


def _version_only(argv: list[str]) -> bool:
    if not argv or not any(item in {"-v", "-V", "--version"} for item in argv):
        return False
    return all(item in {"-v", "-V", "--version", "--json", "--quiet", "-q", "--no-color"} for item in argv)


def _normalize_aliases(args: argparse.Namespace) -> None:
    if getattr(args, "command", "") in _ALIAS_MAP:
        args.command = _ALIAS_MAP[args.command]
    if getattr(args, "context_command", "") in _ALIAS_MAP:
        args.context_command = _ALIAS_MAP[args.context_command]
    if getattr(args, "library_command", "") in _ALIAS_MAP:
        args.library_command = _ALIAS_MAP[args.library_command]


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    raw = list(sys.argv[1:] if argv is None else argv)
    no_color = "--no-color" in raw
    try:
        if _version_only(raw):
            payload = {"ok": True, "version": __version__}
            return _emit(
                payload,
                as_json="--json" in raw,
                quiet=("--quiet" in raw or "-q" in raw),
                no_color=no_color,
            )
        args = parser.parse_args(raw)
        _normalize_aliases(args)
        if not args.command:
            raise CliError("invalid_argument", "Choose a command. `deltarag` with no arguments starts local DeltaRAG Studio.")
        as_json = bool(getattr(args, "json", False))
        quiet = bool(getattr(args, "quiet", False))
        no_color = bool(getattr(args, "no_color", False)) or no_color
        if args.command in {"man", "help"}:
            text = _manual(parser, list(getattr(args, "topic", []) or []))
            if as_json:
                return _emit({"ok": True, "manual": text}, as_json=True, quiet=quiet, no_color=no_color)
            sys.stdout.write(text if text.endswith("\n") else text + "\n")
            return 0
        if args.command == "completion":
            script = generate_completion(parser, args.shell)
            if as_json:
                return _emit({"ok": True, "shell": args.shell, "script": script}, as_json=True, quiet=quiet, no_color=no_color)
            sys.stdout.write(script)
            return 0
        if args.command == "skill":
            result = run_skill(args)
            if getattr(args, "skill_command", "") in {"show", "print"} and not as_json:
                if not quiet:
                    sys.stdout.write(result["content"])
                return 0
            return _emit(result, as_json=as_json, quiet=quiet, no_color=no_color)
        if args.command == "version":
            return _emit(_version_report(args), as_json=as_json, quiet=quiet, no_color=no_color)
        if args.command == "context":
            return _emit(_context(args), as_json=as_json, quiet=quiet, no_color=no_color)
        if args.command == "serve":
            return _serve(args)
        if args.command == "mcp" and getattr(args, "print_config", False):
            _name, record = resolve(getattr(args, "context", ""), getattr(args, "remote_host", ""))
            return _emit(_mcp_config(record), as_json=as_json, quiet=quiet, no_color=no_color)
        if args.command == "mcp":
            os.environ.pop("DELTARAG_API_KEY", None)
            _name, record = resolve(getattr(args, "context", ""), getattr(args, "remote_host", ""))
            if record["kind"] == "remote":
                raise CliError(
                    "invalid_argument",
                    "Local MCP reads this machine. Point the client at the instance /mcp URL for a remote workspace.",
                )
            from deltarag.cli.context import pin_local_storage

            pin_local_storage(record)
            os.environ["DELTARAG_LOOPBACK_OWNER"] = "1"
            from deltarag.interfaces.mcp_server import main as mcp_main

            mcp_main()
            return 0
        name, record = resolve(getattr(args, "context", ""), getattr(args, "remote_host", ""))
        if args.command in {"kb", "doc", "search", "sync"}:
            if record["kind"] == "remote":
                from deltarag.cli.remote import run_remote

                return _emit(run_remote(record, args), as_json=as_json, quiet=quiet, no_color=no_color)
            from deltarag.cli.library import run

            return _emit(asyncio.run(run(record, args)), as_json=as_json, quiet=quiet, no_color=no_color)
        if args.command == "eval":
            if record.get("kind") == "remote" and not getattr(args, "remote_host", ""):
                raise CliError(
                    "invalid_argument",
                    "eval needs an explicit --host. The current remote context is not used.",
                )
            from deltarag.cli.eval import run_eval

            return _emit(run_eval(record, args), as_json=as_json, quiet=quiet, no_color=no_color)
        if args.command == "login":
            return _emit(_login(name, record, args), as_json=as_json, quiet=quiet, no_color=no_color)
        if args.command == "logout":
            return _emit(_logout(record), as_json=as_json, quiet=quiet, no_color=no_color)
        if args.command == "whoami":
            return _emit(_whoami(name, record), as_json=as_json, quiet=quiet, no_color=no_color)
        if args.command == "doctor":
            return _emit(_doctor(name, record), as_json=as_json, quiet=quiet, no_color=no_color)
        raise CliError("invalid_argument", f"Unknown command {args.command}.")
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        sys.stderr.write("\nInterrupted.\n")
        return 130
    except CliError as exc:
        as_json = bool(getattr(args, "json", False)) if "args" in locals() else ("--json" in raw)
        return _fail(exc, as_json=as_json, no_color=no_color)
    except SystemExit as exc:
        code = exc.code
        if code in {None, 0}:
            return 0
        if isinstance(code, int):
            return code
        sys.stderr.write(f"error: invalid_argument: {code}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
