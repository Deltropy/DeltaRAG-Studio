"""Exercise release handoff without a registry, a Docker daemon or publication."""

import json
import os
import shutil
import subprocess
import tarfile
import tomllib
from pathlib import Path

import pytest
import yaml

from scripts import release_channels

ROOT = Path(__file__).resolve().parents[1]
REPO = "Deltropy/DeltaRAG-Studio"
IMAGE = f"ghcr.io/{REPO.lower()}"
COMPOSE = "docker compose --env-file .env -f docker-compose.yml -f compose.ghcr.yml"


def test_installation_examples_in_pypi_source_and_translations():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["readme"] == "README.md"
    for path in ROOT.glob("README*.md"):
        doc = path.read_text(encoding="utf-8")
        assert 'python -m pip install "deltarag==X.Y.Z"' in doc, path
        assert f"{IMAGE}:vX.Y.Z" in doc, path
        assert f"-p 127.0.0.1:18080:8080 -v deltarag_data:/app/data {IMAGE}:latest" in doc, path
        assert "deltarag-compose-vX.Y.Z.tar.gz" in doc and f"{COMPOSE} up" in doc, path
        assert "ghcr.io/deltarag-studio/deltarag:latest" not in doc, path


@pytest.fixture
def staged(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in ("docker-compose.yml", "compose.ghcr.yml"):
        shutil.copy(ROOT / name, tmp_path)
    shutil.copytree(ROOT / "sql", "sql")
    Path("dist").mkdir()
    wheel = Path("dist/deltarag-1.2.3-py3-none-any.whl")
    wheel.touch()
    return wheel


@pytest.mark.parametrize(
    "repository,tag,pypi",
    [(REPO, "v1.2.3", True), (REPO, "v1.2.3-rc.1", False), ("Fork/Studio", "v1.2.3", False)],
)
def test_bundle_and_release_share_versioned_instructions(staged, repository, tag, pypi):
    workflow = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())
    steps = workflow["jobs"]["build-and-release"]["steps"]
    pack = next(s for s in steps if "scripts/release_channels.py" in s.get("run", ""))
    notes = next(s for s in steps if "CHANGELOG.md" in s.get("run", ""))
    assert pack["env"]["RELEASE_TAG"] == "${{ steps.meta.outputs.tag }}"
    assert steps.index(pack) < steps.index(notes) and ">> release_notes.md" in notes["run"]

    release_channels.prepare(repository, tag)
    guide = Path("release_notes.md").read_text()
    image = f"ghcr.io/{repository.lower()}:{tag}"
    archive = Path(f"dist/deltarag-compose-{tag}.tar.gz")
    assert archive.name in guide and staged.name in guide and image in guide
    assert ("deltarag==1.2.3" in guide) is pypi
    assert ("pypi.org" in guide) is pypi
    assert ":latest" not in guide and f"{COMPOSE} config --images" in guide
    assert f"{COMPOSE} up" in guide and "127.0.0.1:18080:8080" in guide
    with tarfile.open(archive) as bundle:
        assert bundle.extractfile("./README.md").read().decode().strip() == guide.strip()
        assert (
            bundle.extractfile("./.env").read().decode().splitlines()[0]
            == f"DELTARAG_IMAGE={image}"
        )
        assert "./sql/001_init.sql" in bundle.getnames()
        override = bundle.extractfile("./compose.ghcr.yml").read().decode()
        assert "DELTARAG_IMAGE:?" in override and ":latest" not in override
    assert f"{IMAGE}:latest" in Path("compose.ghcr.yml").read_text()


@pytest.mark.parametrize("tag", ["v1.2.4", "v1.2.3/invalid"])
def test_invalid_stable_release_stops_before_packaging(staged, tag):
    with pytest.raises(ValueError):
        release_channels.prepare(REPO, tag)
    assert not list(Path("dist").glob("*.tar.gz"))


def test_resolved_release_stack_and_missing_env(staged):
    if (
        not shutil.which("docker")
        or subprocess.run(["docker", "compose", "version"], check=False).returncode
    ):
        pytest.skip("Docker Compose not installed")
    release_channels.prepare(REPO, "v1.2.3")
    with tarfile.open("dist/deltarag-compose-v1.2.3.tar.gz") as bundle:
        bundle.extractall("deploy", filter="data")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DELTARAG_", "COMPOSE_"))}

    def resolve(*, command=COMPOSE, **updates):
        return subprocess.run(
            [*command.split(), "config", "--format", "json"],
            cwd="deploy",
            check=False,
            env=env | updates,
            capture_output=True,
            text=True,
        )

    result = resolve()
    assert result.returncode == 0, result.stderr
    services = json.loads(result.stdout)["services"]
    assert set(services) == {"app", "paradedb", "redis", "qdrant", "rustfs"}
    app = services["app"]
    assert app["image"] == f"{IMAGE}:v1.2.3" and "build" not in app
    assert app["environment"]["DELTARAG_PORT"] == "8000"
    assert app["environment"]["DELTARAG_VECTOR_BACKEND"] == "qdrant"
    assert app["environment"]["DELTARAG_OBJECT_STORE"] == "rustfs_s3"
    assert app["environment"]["DELTARAG_CACHE_BACKEND"] == "redis"
    assert str(app["ports"][0]["published"]) == "18080"
    mirror = "mirror.example.org/studio:v1.2.3"
    assert json.loads(resolve(DELTARAG_IMAGE=mirror).stdout)["services"]["app"]["image"] == mirror
    Path("deploy/.env").unlink()
    assert resolve().returncode != 0
    implicit = resolve(command=COMPOSE.replace(" --env-file .env", ""))
    assert implicit.returncode != 0 and "DELTARAG_IMAGE" in implicit.stderr
