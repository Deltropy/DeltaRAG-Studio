"""Build the versioned Compose bundle and the installation section of its Release."""

import os
import re
import shutil
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

COMPOSE = "docker compose --env-file .env -f docker-compose.yml -f compose.ghcr.yml"


def prepare(repository: str, tag: str) -> None:
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9.-]+)?", tag):
        raise ValueError("Invalid release tag")
    dist = Path("dist")
    (wheel,) = dist.glob("deltarag-*-py3-none-any.whl")
    version = tag[1:]
    image = f"ghcr.io/{repository.lower()}:{tag}"
    archive = dist / f"deltarag-compose-{tag}.tar.gz"
    pypi = ""
    if repository.lower() == "deltropy/deltarag-studio" and "-" not in tag:
        if wheel.name != f"deltarag-{version}-py3-none-any.whl":
            raise ValueError("Release tag and wheel do not match")
        pypi = (
            f" After [PyPI publication](https://pypi.org/project/deltarag/{version}/),"
            f' you can instead run `python -m pip install "deltarag=={version}"`.'
        )

    guide = f"""## Install DeltaRAG Studio {tag}

Choose **one** option. Verify downloaded files against `SHA256SUMS` from this release.

**Python** — Download `{wheel.name}` into the current directory.{pypi}

```sh
python -m pip install ./{wheel.name}
deltarag
```

Open http://127.0.0.1:8000 (default SQLite data: `~/.deltarag`).

**Single container** — Open http://127.0.0.1:18080. For first setup, read the
private admin token with `docker exec deltarag cat /app/data/.bootstrap-token`.

```sh
docker run -d --name deltarag -p 127.0.0.1:18080:8080 -v deltarag_data:/app/data {image}
```

**Compose** — Extract `{archive.name}` into its own directory, including `.env`.
Run there in a clean shell: exported variables override `.env`. Check that the
images include `{image}`, ParadeDB, Qdrant, RustFS and Redis before starting.
For first setup, set `DELTARAG_BOOTSTRAP_TOKEN` privately in the shell.

```sh
{COMPOSE} config --images
{COMPOSE} up -d --wait --pull always
```

Open http://127.0.0.1:18080 (container port 8000). Keep `./data` and the database volumes.
"""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copy("docker-compose.yml", root)
        shutil.copytree("sql", root / "sql")
        # Only the release override requires a pin. Source checkouts still default to latest.
        (root / "compose.ghcr.yml").write_text(
            "services:\n"
            "  app:\n"
            "    image: ${DELTARAG_IMAGE:?Restore the release .env or specify DELTARAG_IMAGE}\n"
            "    build: !reset null\n",
            encoding="utf-8",
        )
        (root / ".env").write_text(
            f"DELTARAG_IMAGE={image}\n"
            "COMPOSE_PROFILES=enterprise\n"
            "DELTARAG_VECTOR_BACKEND=qdrant\n"
            "DELTARAG_OBJECT_STORE=rustfs_s3\n"
            "DELTARAG_CACHE_BACKEND=redis\n",
            encoding="utf-8",
        )
        (root / "README.md").write_text(guide, encoding="utf-8")
        with tarfile.open(archive, "w:gz") as bundle:
            bundle.add(root, arcname=".")
    Path("release_notes.md").write_text(guide + "\n", encoding="utf-8")


if __name__ == "__main__":
    prepare(os.environ["GITHUB_REPOSITORY"], os.environ["RELEASE_TAG"])
