"""Tests for `deltarag skill` (show, install, status, uninstall)."""

from __future__ import annotations

import json

from deltarag.cli.main import main


def test_skill_show_outputs_valid_frontmatter_and_json(capsys):
    assert main(["skill", "show"]) == 0
    raw = capsys.readouterr().out
    assert raw.startswith("---\nname: deltarag\n")
    assert "deltarag search" in raw

    assert main(["skill", "print", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["name"] == "deltarag"
    assert payload["content"] == raw


def test_skill_install_status_update_and_uninstall_custom_dir(tmp_path, capsys):
    target_root = tmp_path / "custom-skills"

    assert main(["skill", "status", "--dir", str(target_root), "--json"]) == 0
    before = json.loads(capsys.readouterr().out)
    assert before["skill_targets"][0]["status"] == "not_installed"

    assert main(["skill", "install", "--dir", str(target_root), "--json"]) == 0
    installed = json.loads(capsys.readouterr().out)
    assert installed["skill_targets"][0]["status"] == "installed"
    skill_file = target_root / "deltarag" / "SKILL.md"
    assert skill_file.is_file()

    # Re-installing identical content is idempotent.
    assert main(["skill", "install", "--dir", str(target_root), "--json"]) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["skill_targets"][0]["status"] == "unchanged"

    # Outdated detection and update.
    skill_file.write_text("stale content\n", encoding="utf-8")
    assert main(["skill", "status", "--dir", str(target_root), "--json"]) == 0
    outdated = json.loads(capsys.readouterr().out)
    assert outdated["skill_targets"][0]["status"] == "outdated"

    assert main(["skill", "install", "--dir", str(target_root), "--json"]) == 0
    updated = json.loads(capsys.readouterr().out)
    assert updated["skill_targets"][0]["status"] == "updated"

    # Human table rendering works.
    assert main(["skill", "ls", "--dir", str(target_root)]) == 0
    table = capsys.readouterr().out
    assert "AGENT" in table and "installed" in table

    # Uninstall removes the file and cleans up the empty deltarag directory.
    assert main(["skill", "rm", "--dir", str(target_root), "--json"]) == 0
    removed = json.loads(capsys.readouterr().out)
    assert removed["skill_targets"][0]["status"] == "removed"
    assert not skill_file.exists()
    assert not (target_root / "deltarag").exists()


def test_skill_install_project_and_all_agents(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["skill", "install", "--project", "--agent", "all", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    agents = {row["agent"]: row["status"] for row in payload["skill_targets"]}
    assert set(agents) == {"agents", "claude", "codex", "cursor", "antigravity"}
    assert all(status == "installed" for status in agents.values())
    assert (tmp_path / ".agents" / "skills" / "deltarag" / "SKILL.md").is_file()
    assert (tmp_path / ".claude" / "skills" / "deltarag" / "SKILL.md").is_file()
    assert (tmp_path / ".codex" / "skills" / "deltarag" / "SKILL.md").is_file()
    assert (tmp_path / ".cursor" / "skills" / "deltarag" / "SKILL.md").is_file()
    assert (tmp_path / ".agent" / "skills" / "deltarag" / "SKILL.md").is_file()


def test_skill_agy_alias_maps_to_antigravity(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["skill", "install", "--project", "--agent", "agy", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["skill_targets"][0]["agent"] == "antigravity"
    assert payload["skill_targets"][0]["status"] == "installed"
