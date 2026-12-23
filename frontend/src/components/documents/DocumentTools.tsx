import type { Table } from "@tanstack/react-table";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { Link } from "react-router-dom";
import type { DocLineage } from "@/api/types";
import { Button } from "@/components/ui/primitives";
import { useI18n } from "@/i18n";

export function SearchDocument({ doc }: { doc: DocLineage }) {
  const { t } = useI18n();
  if (doc.is_deleted) return null;
  return (
    <Link to={`/playground?document=${encodeURIComponent(doc.lineage_id)}`}
      title={t("studio.within")} aria-label={t("studio.within")}
      className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-hairline hover:bg-muted">
      <Search className="h-3.5 w-3.5" />
    </Link>
  );
}

export function DocumentPager({ table }: { table: Table<DocLineage> }) {
  const { t } = useI18n();
  const { pageIndex, pageSize } = table.getState().pagination;
  const total = table.getFilteredRowModel().rows.length;
  if (total <= pageSize) return null;
  return (
    <div className="flex items-center justify-end gap-2 text-xs tabular-nums text-fg-muted">
      <span aria-live="polite">{pageIndex * pageSize + 1}–{Math.min(total, (pageIndex + 1) * pageSize)} / {total}</span>
      <Button size="sm" variant="secondary" disabled={!table.getCanPreviousPage()}
        aria-label={t("studio.prev")} onClick={() => table.previousPage()}><ChevronLeft size={14} /></Button>
      <Button size="sm" variant="secondary" disabled={!table.getCanNextPage()}
        aria-label={t("studio.next")} onClick={() => table.nextPage()}><ChevronRight size={14} /></Button>
    </div>
  );
}

export function matchesDocument(doc: DocLineage, query: string) {
  const fields = [doc.title, doc.external_id, doc.lineage_id, doc.source_format].join(" ").toLowerCase();
  return query.toLowerCase().trim().split(/\s+/).every(token => fields.includes(token));
}

export function DocumentFilters({ table, revised, visual, setRevised, setVisual, active, reset, total }: {
  table: Table<DocLineage>;
  revised: boolean;
  visual: boolean;
  setRevised: (checked: boolean) => void;
  setVisual: (checked: boolean) => void;
  active: boolean;
  reset: () => void;
  total: number;
}) {
  const { t } = useI18n();
  return (
      <div className="flex flex-wrap items-center gap-3 text-xs text-fg-secondary">
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={revised} onChange={e => setRevised(e.target.checked)} />
          {t("studio.revised")}
        </label>
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={visual} onChange={e => setVisual(e.target.checked)} />
          {t("studio.visual")}
        </label>
        {active && (
          <Button size="sm" variant="ghost" onClick={reset}>{t("studio.reset")} · {table.getFilteredRowModel().rows.length} / {total}</Button>
        )}
        <div className="ml-auto"><DocumentPager table={table} /></div>
      </div>
  );
}
