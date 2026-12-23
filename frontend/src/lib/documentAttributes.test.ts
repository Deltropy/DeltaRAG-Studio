import { afterEach, expect, it, vi } from "vitest";
import { attributeRows, compileAttributes, sameAttributes } from "./documentAttributes";
import { readEditorDraft, writeEditorDraft } from "./editorDraft";
import { compareAttributes } from "@/components/diff/AttributeDiff";

afterEach(() => vi.unstubAllGlobals());

it("validates limits, trims values and rejects duplicate keys without discarding rows", () => {
  const row = { field: " team ", value: " 研发 " };
  expect(compileAttributes([row])).toEqual({ team: "研发" });
  expect(compileAttributes([row, { ...row, field: "team" }])).toBeNull();
  for (const field of ["_invalid", "2field", "a".repeat(65)]) {
    expect(compileAttributes([{ ...row, field }])).toBeNull();
  }
  for (const value of ["", "a\tb", "字".repeat(201)]) {
    expect(compileAttributes([{ ...row, value }])).toBeNull();
  }
  expect(compileAttributes([])).toEqual({});
  expect(compileAttributes(Array.from({ length: 33 }, (_, i) => ({ field: "n" + i, value: "a" })))).toBeNull();
});

it("distinguishes removal, replacement and insertion, including inherited JS property names", () => {
  const old = { a: "1", b: "2", same: "unchanged" };
  const next = { a: "2", constructor: "name", same: "unchanged" };
  expect(compareAttributes(old, next)).toEqual([
    { field: "a", previous: "1", current: "2" },
    { field: "b", previous: "2", current: undefined },
    { field: "constructor", previous: undefined, current: "name" },
  ]);
  expect(sameAttributes(attributeRows(old), attributeRows(old).reverse())).toBe(true);
  expect(sameAttributes(attributeRows(old), [])).toBe(false);
});

it("restores incomplete attribute rows, accepts legacy drafts and rejects malformed rows", () => {
  const storage = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => storage.get(key),
    setItem: (key: string, value: string) => storage.set(key, value),
  });
  const base = { version: 1, savedAt: 123, markdown: "draft" };
  for (const draft of [base, { ...base, attributes: [{ field: "department", value: "" }] }]) {
    writeEditorDraft("key", draft);
    expect(readEditorDraft("key")).toEqual(draft);
  }
  storage.set("key", JSON.stringify({ ...base, attributes: [null] }));
  expect(readEditorDraft("key")).toBeNull();
});
