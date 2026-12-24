import type { RecentCommitItem } from "@/api/types";

export function versionPath(page: "diff" | "tree", lineage: string, version?: number, from?: number) {
  const path = `/${page}/${encodeURIComponent(lineage)}`;
  if (version == null) return path;
  const params = new URLSearchParams({ version: String(version) });
  if (page === "tree" && from != null) params.set("from", String(from));
  return `${path}?${params}`;
}

// An explicit but invalid revision must never resolve to the latest revision.
export function readVersion(value: string | null, fallback: number): number | null {
  if (value === null) return fallback;
  if (!/^[1-9]\d*$/.test(value) || !Number.isSafeInteger(Number(value))) return null;
  return Number(value);
}

export function treeRange(params: URLSearchParams, latest: number) {
  const version = readVersion(params.get("version"), latest);
  if (!version || version > latest) return null;
  const from = readVersion(params.get("from"), Math.max(1, version - 1));
  if (!from || from > latest) return null;
  return { version, from };
}

export function matchesCommit(item: Pick<RecentCommitItem, "title" | "external_id" | "version" | "source_format">, query: string, revisionsOnly: boolean) {
  if (revisionsOnly && item.version === 1) return false;
  const fields = [item.title, item.external_id, item.source_format].join(" ").toLowerCase();
  return query.toLowerCase().trim().split(/\s+/).every(token =>
    /^v\d+$/.test(token) ? token === `v${item.version}` : fields.includes(token)
  );
}
