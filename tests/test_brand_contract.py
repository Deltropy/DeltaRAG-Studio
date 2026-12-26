"""Offline checks for public defaults, not historical names or operator overrides."""

import json
import re
import tomllib
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

import pytest
import yaml

from deltarag.cli import context, main
from deltarag.config import DemoConfig
from deltarag.interfaces import release_check, repository_info

ROOT = Path(__file__).resolve().parents[1]
BRAND = json.loads((ROOT / "tests/brand.json").read_text(encoding="utf-8"))
PRODUCT = BRAND["product"]
ORG = BRAND["organization"]
BYLINE = f"{PRODUCT} by {ORG} — "
SLUG = BRAND["repository"]
GITHUB = f"https://github.com/{SLUG}"
CLOUD = BRAND["cloud"]


def test_python_package_identity():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["description"].startswith(BYLINE), "pyproject.toml: description"
    for field, url in {
        "Homepage": BRAND["product_url"],
        "Organization": BRAND["website"],
        "Repository": GITHUB,
        "Issues": f"{GITHUB}/issues",
        "Cloud": CLOUD,
    }.items():
        assert project["urls"].get(field) == url, f"pyproject.toml: project.urls.{field}"


def test_github_release_and_repository_targets():
    assert release_check.REPO == SLUG
    assert release_check.REPO_URL == GITHUB
    assert release_check.RELEASES_URL == f"{GITHUB}/releases"
    assert release_check.LATEST_API == f"https://api.github.com/repos/{SLUG}/releases/latest"
    assert release_check.RAW_CHANGELOG == f"https://raw.githubusercontent.com/{SLUG}"
    assert repository_info.REPO == SLUG
    assert repository_info.REPO_URL == GITHUB


@pytest.mark.parametrize(
    "workflow,job", [("release.yml", "dispatch-pypi"), ("publish-pypi.yml", "test")]
)
def test_publication_repository(workflow, job):
    path = ROOT / ".github/workflows" / workflow
    condition = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"][job]["if"]
    assert re.findall(r"github\.repository\s*==\s*'([^']+)'", condition) == [SLUG], workflow


def test_cli_default_is_official_but_remote_context_wins():
    assert main._parser().description.startswith(f"{PRODUCT} ")
    assert context.OFFICIAL_CLOUD_HOST == CLOUD
    assert main._login_host({"kind": "local"}) == CLOUD
    private = "https://studio.example.org"
    assert main._login_host({"kind": "remote", "host": private}) == private


@pytest.mark.parametrize("filename", ["docker-compose.demo.yml", "docker-compose.demo-full.yml"])
def test_demo_name_default(filename):
    demo = f"{PRODUCT} Live Demo"
    assert DemoConfig().workspace_name == demo
    compose = yaml.safe_load((ROOT / filename).read_text(encoding="utf-8"))
    env = compose["services"]["app"]["environment"]
    key = "DELTARAG_DEMO_WORKSPACE_NAME"
    assert env[key] == f"${{{key}:-{demo}}}", filename


class Head(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.title = ""
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            values = dict(attrs)
            self.meta[values.get("name")] = values.get("content")
        elif tag == "title":
            self.in_title = True

    def handle_data(self, data):
        if self.in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False


def test_browser_and_installed_app_identity():
    head = Head()
    head.feed((ROOT / "frontend/index.html").read_text(encoding="utf-8"))
    assert head.title.startswith(f"{PRODUCT} — "), "frontend/index.html: title"
    for field in ("application-name", "apple-mobile-web-app-title"):
        assert head.meta.get(field) == PRODUCT, f"frontend/index.html: {field}"
    assert head.meta["description"].startswith(BYLINE), "frontend/index.html: description"
    manifest = json.loads(
        (ROOT / "frontend/public/manifest.webmanifest").read_text(encoding="utf-8")
    )
    for field in ("name", "short_name"):
        assert manifest.get(field) == PRODUCT, f"manifest.webmanifest: {field}"
    assert manifest["description"].startswith(BYLINE), "manifest.webmanifest: description"


def check_readme(text):
    # Parse just the public header, not sample commands, changelogs or historical URLs.
    header = re.search(r"<h1\b.*?GitHub</a>\s*</p>", text, re.DOTALL)
    assert header, "missing README title or GitHub navigation"
    root = ElementTree.fromstring(f"<header>{header[0]}</header>")
    assert root.findtext("h1") == PRODUCT, "README heading"
    author = root.find(".//strong/a")
    assert author is not None and author.text == ORG, "README organization"
    assert author.get("href") == BRAND["website"], "README organization website"
    badge = root.find(".//img")
    assert badge is not None and badge.get("src", "").split("?")[0] == (
        f"https://img.shields.io/github/v/release/{SLUG}"
    ), "README release badge"
    links = root[-1].findall("a")
    assert len(links) == 4, "README navigation"
    assert (links[0].text or "").split()[:1] == [ORG], "README organization label"
    for link, (role, url) in zip(
        links,
        [
            ("organization", BRAND["website"]),
            ("product", BRAND["product_url"]),
            ("cloud", CLOUD),
            ("GitHub", GITHUB),
        ],
        strict=True,
    ):
        assert link.get("href") == url, f"README navigation: {role}"

    # A correct header must not mask a stale CLI instruction (or vice versa).
    paragraphs = [p for p in text.split("\n\n") if "`login`" in p and "`--host`" in p]
    assert len(paragraphs) == 1, "README login instructions"
    assert re.findall(r"`(https?://[^`]+)`", paragraphs[0]) == [CLOUD], "README login default"


# Pick up new locales automatically without silently dropping an existing translation.
READMES = {
    "README.md",
    *(f"README.{lang}.md" for lang in ("de", "es", "fr", "ja", "zh-CN", "zh-TW")),
}
READMES.update(p.name for p in ROOT.glob("README.*.md"))


@pytest.mark.parametrize("filename", sorted(READMES))
def test_readme_brand(filename):
    check_readme((ROOT / filename).read_text(encoding="utf-8"))
