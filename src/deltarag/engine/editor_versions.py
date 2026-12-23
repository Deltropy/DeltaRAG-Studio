"""Version checks for Studio text commits and reads of immutable document attributes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from deltarag.directory_binding import replace_text
from deltarag.engine.hasher import compute_blake3_bytes
from deltarag.models import ConcurrencyConflictError
from deltarag.storage.base import StorageBackend


@dataclass
class TextWriteGuard:
    expected: int
    target: Path | None
    content: str
    replaced: bool = False

    async def prepare(
        self, storage: StorageBackend, collection_id: str, external_id: str, digest: str,
    ) -> str:
        """Run under the shared write lease on every attempt, before touching a bound file."""
        lineage = await storage.get_lineage_by_external_id(collection_id, external_id)
        current = lineage.current_version if lineage and not lineage.is_deleted else 0
        if current != self.expected:
            raise ConcurrencyConflictError(
                f"Document {external_id} is version {current}, not {self.expected}."
            )
        if self.target is None or self.replaced:
            return digest
        replace_text(self.target, self.content)
        self.replaced = True
        return compute_blake3_bytes(self.target.read_bytes())


async def read_attributes(storage: StorageBackend, lineage_id: str, version: int) -> dict[str, str]:
    return {key: value for key, value, _ in await storage.version_attributes(lineage_id, version)}


async def version_metadata(
    storage: StorageBackend, name: str, lineage_id: str, version: int,
) -> dict[str, str]:
    collection = await storage.get_collection(name)
    lineage = await storage.get_lineage(lineage_id)
    if not collection or not lineage or lineage.collection_id != collection.collection_id:
        raise KeyError("Document lineage not found in collection.")
    if not await storage.get_version(lineage_id, version):
        raise KeyError("Document version not found.")
    return await read_attributes(storage, lineage_id, version)
