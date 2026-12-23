import { expect, it } from "vitest";
import type { DocLineage, SearchResponse } from "@/api/types";
import { matchesDocument } from "@/components/documents/DocumentTools";
import { compileFilters, type Filter } from "./MetadataFilters";
import { compareHits } from "./RunReview";

it("matches tokens across the document title, format and both IDs", () => {
  const doc = { title: "Test", external_id: "notes", source_format: "pdf", lineage_id: "abcdef" } as DocLineage;
  expect(matchesDocument(doc, "PDF abc NOTE test")).toBe(true);
  expect(matchesDocument(doc, "Test docx")).toBe(false);
});

it("never silently drops invalid metadata constraints", () => {
  const row: Filter = { field: "dept", op: "in", value: "A， B", end: "" };
  const date: Filter = { field: "day", op: "date", value: "2025-01-01", end: "2026-01-01" };
  expect(compileFilters([])).toBeUndefined();
  expect(compileFilters([row, date])).toEqual({
    dept: { in: ["A", "B"] }, day: { gte: date.value, lt: date.end },
  });
  expect(compileFilters([row, row])).toBeNull();
  expect(compileFilters([{ ...date, end: date.value }])).toBeNull();
  expect(compileFilters([{ ...row, value: "A," }])).toBeNull();
  expect(compileFilters([{ ...row, field: "" }])).toBeNull();
});

it("separates reused chunks by version when comparing results", () => {
  const result = (version: number) => ({
    hits: [1, version].map(v => ({ chunk: { lineage_id: "doc", chunk_id: "abc", version: v } })),
  } as SearchResponse);
  expect(compareHits(result(2), result(3))).toEqual({ shared: 1, removed: 1, added: 1 });
});
