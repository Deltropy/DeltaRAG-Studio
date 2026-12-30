"""Tests for modern CLI ergonomics: rendering, colors, typos, aliases, completions, and signals."""

from __future__ import annotations

import json
import sys

import pytest

from deltarag.cli.main import main
from deltarag.cli.ui import color_enabled, format_error, render_human


def test_help_is_clean_and_includes_examples_and_subcommand_descriptions(capsys):
    assert main(["man"]) == 0
    out = capsys.readouterr().out
    assert "DeltaRAG Studio command line" in out
    assert "examples:" in out
    assert "completion" in out
    assert "{context,whoami," not in out

    assert main(["man", "kb"]) == 0
    kb_help = capsys.readouterr().out
    assert "Create a knowledge base." in kb_help
    assert "List knowledge bases" in kb_help


def test_typo_suggestion_on_unknown_command_and_man(capsys):
    assert main(["serach", "hello"]) == 1
    err = capsys.readouterr().err
    assert "error: invalid_argument:" in err
    assert "Did you mean 'search'?" in err

    assert main(["man", "docter"]) == 1
    err2 = capsys.readouterr().err
    assert "Did you mean 'doctor'?" in err2


def test_json_flag_emits_structured_error_even_on_parse_failure(capsys):
    assert main(["serach", "--json"]) == 1
    captured = capsys.readouterr()
    assert "error: invalid_argument:" in captured.err
    body = json.loads(captured.out)
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_argument"
    assert "search" in body["error"]["message"]


def test_aliases_and_short_flags_work(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DELTARAG_HOME", str(tmp_path))
    monkeypatch.delenv("DELTARAG_CONFIG", raising=False)
    monkeypatch.delenv("DELTARAG_CONTEXT", raising=False)
    monkeypatch.delenv("DELTARAG_API_KEY", raising=False)

    assert main(["ctx", "ls", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["current"] == "local"

    assert main(["kb", "create", "docs", "-q"]) == 0
    assert capsys.readouterr().out == ""

    assert main(["kb", "ls"]) == 0
    table = capsys.readouterr().out
    assert "NAME" in table and "docs" in table

    assert main(["kb", "rm", "docs", "-y", "--json"]) == 0
    removed = json.loads(capsys.readouterr().out)
    assert removed["ok"] is True


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish", "powershell"])
def test_shell_completion_generation(shell: str, capsys):
    assert main(["completion", shell]) == 0
    script = capsys.readouterr().out
    assert "deltarag" in script
    assert "search" in script
    assert "doctor" in script

    assert main(["completion", shell, "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["shell"] == shell
    assert payload["script"] == script


def test_human_renderers_format_search_doctor_and_documents_cleanly():
    search_out = render_human(
        {
            "ok": True,
            "hits": [
                {
                    "external_id": "pricing.md",
                    "version": 3,
                    "page": 2,
                    "section_path": "Enterprise",
                    "score": 0.9124,
                    "content": "Annual plans include dedicated support.",
                }
            ],
        },
        color=False,
    )
    assert "[1] pricing.md v3 p.2 · Enterprise  (0.912)" in search_out
    assert "Annual plans include dedicated support." in search_out

    doctor_out = render_human(
        {
            "ok": True,
            "version": "0.3.11",
            "python": "3.12.16",
            "context": "local",
            "kind": "local",
            "home_writable": True,
            "studio": True,
            "schema_version": 10,
            "schema_expected": 10,
            "warnings": ["Back up this home while no command is writing."],
        },
        color=False,
    )
    assert "✓ DeltaRAG Studio 0.3.11" in doctor_out
    assert "Warnings:" in doctor_out
    assert "! Back up this home" in doctor_out

    docs_out = render_human(
        {
            "ok": True,
            "kb": "notes",
            "documents": [
                {"external_id": "a.md", "current_version": 2, "deleted": False, "title": "Spec"},
            ],
        },
        color=False,
    )
    assert "EXTERNAL ID" in docs_out and "a.md" in docs_out and "v2" in docs_out


def test_color_respects_no_color_and_force_color(monkeypatch):
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert color_enabled(sys.stdout) is False

    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert color_enabled(sys.stdout) is True
    assert color_enabled(sys.stdout, no_color=True) is False

    styled = format_error("unauthorized", "bad token", color=False, hint="Run `deltarag login`.")
    assert styled.startswith("error: unauthorized: bad token\n")
    assert "hint: Run `deltarag login`." in styled


def test_keyboard_interrupt_exits_with_130(monkeypatch, capsys):
    monkeypatch.setattr("deltarag.cli.main._context", lambda _args: (_ for _ in ()).throw(KeyboardInterrupt()))
    assert main(["context", "list"]) == 130
    assert "Interrupted." in capsys.readouterr().err
