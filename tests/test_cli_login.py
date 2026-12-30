"""CLI login stores a remote API key outside the context file."""

from __future__ import annotations

import json
import os

from deltarag.cli.context import OFFICIAL_CLOUD_HOST
from deltarag.cli.main import main

_KEY = "dr_" + ("a" * 24)
_OTHER = "dr_" + ("b" * 24)


def _json(capsys, code: int) -> dict:
    assert code == 0, capsys.readouterr()
    out, err = capsys.readouterr()
    assert err == ""
    return json.loads(out)


def test_login_keeps_the_local_context_and_hides_the_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DELTARAG_HOME", str(tmp_path))
    monkeypatch.delenv("DELTARAG_API_KEY", raising=False)
    monkeypatch.setattr(
        "deltarag.cli.main._remote_health",
        lambda host: {"status": "ok", "version": "0.3.5"},
    )
    monkeypatch.setattr("deltarag.cli.main._revoke_remote", lambda host, key: True)

    cloud = _json(capsys, main(["--json", "login", "--api-key", _KEY]))
    assert OFFICIAL_CLOUD_HOST == "https://studio.deltropy.com"
    assert cloud["host"] == "https://studio.deltropy.com"
    assert cloud["context"] == ""
    assert _json(capsys, main(["context", "show", "--json"]))["context"]["name"] == "local"
    identity = _json(capsys, main(["whoami", "--json"]))
    assert identity["kind"] == "local"
    assert identity["cloud_host"] == "https://studio.deltropy.com"
    assert identity["cloud_key_prefix"] == "dr_a…"
    assert _KEY not in json.dumps(identity)
    manual = _json(capsys, main(["man", "--json"]))
    assert "https://studio.deltropy.com" in manual["manual"]
    printed = _json(capsys, main(["--json", "mcp", "--print-config"]))
    assert printed["transport"] == "stdio"
    assert "url" not in printed
    _json(capsys, main(["--json", "logout"]))
    assert main(["login", "--host", "http://kb.example.test", "--api-key", _KEY]) == 1
    assert "https" in capsys.readouterr().err

    explicit_legacy = _json(capsys, main([
        "--host", "https://app.deltarag.org", "--json", "login", "--api-key", _KEY,
    ]))
    assert explicit_legacy["host"] == "https://app.deltarag.org"
    _json(capsys, main(["--host", "https://app.deltarag.org", "--json", "logout"]))

    _json(capsys, main(["context", "create", "corp", "--host", "https://corp.example.test", "--json"]))
    _json(capsys, main(["context", "use", "corp", "--json"]))
    corp_login = _json(capsys, main(["--json", "login", "--api-key", _KEY]))
    assert corp_login["host"] == "https://corp.example.test"
    assert corp_login["context"] == "corp"
    _json(capsys, main(["--json", "logout"]))
    _json(capsys, main(["context", "use", "local", "--json"]))
    _json(capsys, main(["context", "delete", "corp", "--json"]))

    logged = _json(capsys, main([
        "--host", "https://kb.example.test", "--json", "login", "--api-key", _KEY,
    ]))
    assert logged["host"] == "https://kb.example.test"
    assert logged["key_prefix"] == "dr_a…"
    assert _KEY not in json.dumps(logged)
    shown = _json(capsys, main(["context", "show", "--json"]))
    assert shown["context"]["name"] == "local"
    stored = (tmp_path / "contexts.json").read_text(encoding="utf-8") if (tmp_path / "contexts.json").is_file() else ""
    secret_file = (tmp_path / "credentials" / "keys.json").read_text(encoding="utf-8")
    assert _KEY not in stored
    assert _KEY in secret_file
    if os.name == "nt":
        from deltarag.cli.credentials import credential_file_has_broad_access

        assert not credential_file_has_broad_access()
    else:
        assert os.stat(tmp_path / "credentials" / "keys.json").st_mode & 0o777 == 0o600

    who = _json(capsys, main(["--host", "https://kb.example.test", "--json", "whoami"]))
    assert who["authenticated"] is True
    assert who["key_prefix"] == "dr_a…"
    assert _KEY not in json.dumps(who)

    _json(capsys, main(["--host", "https://other.example.test", "--json", "login", "--api-key", _OTHER]))
    other = _json(capsys, main(["--host", "https://other.example.test", "--json", "whoami"]))
    first = _json(capsys, main(["--host", "https://kb.example.test", "--json", "whoami"]))
    assert other["key_prefix"] == "dr_b…"
    assert first["key_prefix"] == "dr_a…"

    printed = _json(capsys, main(["--host", "https://kb.example.test", "--json", "mcp", "--print-config"]))
    rendered = json.dumps(printed)
    assert printed["url"] == "https://kb.example.test/mcp"
    assert _KEY not in rendered and _OTHER not in rendered

    _json(capsys, main(["--host", "https://kb.example.test", "--json", "logout"]))
    gone = _json(capsys, main(["--host", "https://kb.example.test", "--json", "whoami"]))
    assert gone["authenticated"] is False
    assert _KEY not in (tmp_path / "credentials" / "keys.json").read_text(encoding="utf-8")
