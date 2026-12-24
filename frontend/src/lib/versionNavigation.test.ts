import { describe, expect, it } from "vitest";
import { matchesCommit, readVersion, treeRange, versionPath } from "./versionNavigation";

describe("version links", () => {
  it("preserves the selected revision and comparison baseline", () => {
    expect(versionPath("diff", "a b", 2)).toBe("/diff/a%20b?version=2");
    const link = new URL(versionPath("tree", "doc", 3, 1), "https://example.test");
    expect(treeRange(link.searchParams, 5)).toEqual({ version: 3, from: 1 });
  });

  it("defaults to latest only without an explicit version", () => {
    expect(readVersion(null, 4)).toBe(4);
    expect(treeRange(new URLSearchParams(), 4)).toEqual({ version: 4, from: 3 });
    expect(treeRange(new URLSearchParams("version=1"), 4)).toEqual({ version: 1, from: 1 });
  });

  it.each(["", "0", "-1", "3.2", "2e0", "xyz", "9007199254740992"])("rejects %s", value => {
    expect(readVersion(value, 3)).toBeNull();
  });

  it("rejects unavailable revisions on either side", () => {
    expect(treeRange(new URLSearchParams("version=4"), 3)).toBeNull();
    expect(treeRange(new URLSearchParams("version=2&from=4"), 3)).toBeNull();
  });
});

describe("recent updates", () => {
  const item = { title: "Studio Guide", external_id: "a.md", source_format: "markdown", version: 2 };
  it("matches words across fields and version numbers exactly", () => {
    expect(matchesCommit(item, "  studio a.md MARKDOWN V2 ", true)).toBe(true);
    expect(matchesCommit({ ...item, version: 20 }, "v2", false)).toBe(false);
    expect(matchesCommit(item, "guide manual", false)).toBe(false);
  });

  it("excludes initial imports only when requested", () => {
    const first = { ...item, version: 1 };
    expect(matchesCommit(first, "", true)).toBe(false);
    expect(matchesCommit(first, "", false)).toBe(true);
  });
});
