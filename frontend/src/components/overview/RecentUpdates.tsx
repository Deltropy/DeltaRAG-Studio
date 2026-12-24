import { ArrowRight, BookOpen, FileDiff, RefreshCw, Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import type { RecentCommitItem } from "@/api/types";
import { DocumentPreviewDrawer } from "@/components/documents/DocumentReaderPanel";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import { useI18n } from "@/i18n";
import { cn, formatDateTime, formatMs, formatPercent } from "@/lib/utils";
import { matchesCommit, versionPath } from "@/lib/versionNavigation";

function ChangeBar({ item }: { item: RecentCommitItem }) {
  const { t } = useI18n();
  const summary = item.diff_summary;
  const actions = [
    ["reused", "bg-delta-reused"], ["shifted", "bg-delta-shifted"],
    ["inserted", "bg-delta-inserted"], ["expired", "bg-delta-expired"],
  ] as const;
  const total = Math.max(1, actions.reduce((sum, [key]) => sum + (summary[key] ?? 0), 0));
  return (
    <div className="hidden flex-col items-end gap-1 lg:flex">
      <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-muted">
        {actions.map(([key, color]) => (
          <span key={key} className={color} style={{ width: `${(summary[key] ?? 0) * 100 / total}%` }} />
        ))}
      </div>
      <div className="flex gap-2 text-[10px] tabular-nums text-fg-muted">
        {actions.map(([key]) => <span key={key}>{t(`delta.${key}`)} {summary[key] ?? 0}</span>)}
      </div>
    </div>
  );
}

export function RecentUpdates({ commits, collection, refresh, refreshing }: {
  commits: RecentCommitItem[]; collection: string; refresh: () => void; refreshing: boolean;
}) {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const [revisionsOnly, setRevisionsOnly] = useState(false);
  const [preview, setPreview] = useState<RecentCommitItem | null>(null);
  const [shown, setShown] = useState(15);
  const filtered = commits.filter(item => matchesCommit(item, query, revisionsOnly));
  const reset = () => { setQuery(""); setRevisionsOnly(false); setShown(15); };
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 pt-3">
        <h2 className="flex items-center gap-2 text-[13px] font-semibold">
          <FileDiff size={16} />{t("overview.recentCommits")}
          <Button size="sm" variant="ghost" aria-label={t("usage.refresh")} title={t("usage.refresh")}
            disabled={refreshing} onClick={refresh}>
            <RefreshCw size={13} className={cn(refreshing && "animate-spin")} />
          </Button>
        </h2>
        <Link className="flex items-center gap-1 text-xs hover:underline" to="/documents">
          {t("overview.allDocs")} <ArrowRight size={14} />
        </Link>
      </div>
      <div className="flex flex-wrap items-center gap-3 border-b border-hairline px-4 py-3 text-xs text-fg-secondary">
        <div className="relative w-full sm:w-72">
          <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-fg-muted" />
          <Input type="search" className="pl-8" aria-label={t("studio.historySearch")}
            placeholder={t("studio.historySearch")} value={query}
            onChange={e => { setQuery(e.target.value); setShown(15); }} />
        </div>
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={revisionsOnly}
            onChange={e => { setRevisionsOnly(e.target.checked); setShown(15); }} />
          {t("studio.revisionsOnly")}
        </label>
        {(query || revisionsOnly) &&
          <Button size="sm" variant="ghost" onClick={reset}>{t("studio.reset")}</Button>}
        <span className="ml-auto tabular-nums text-fg-muted" aria-live="polite">
          {commits.length === 100 && <span className="mr-2">{t("studio.historyLimit")}</span>}
          {filtered.length} / {commits.length}
        </span>
      </div>
      <div className="divide-y divide-hairline">
        {!filtered.length && <p className="py-8 text-center text-xs text-fg-muted">{t("diff.noMatch")}</p>}
        {filtered.slice(0, shown).map(item => (
          <div className="flex items-center gap-2 px-3 hover:bg-elevated/60 sm:px-4" key={item.version_id}>
            <Link to={versionPath("diff", item.lineage_id, item.version)}
              className="flex min-w-0 flex-1 items-center gap-3 py-3 sm:gap-4">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span className="truncate text-[13px] font-medium">{item.title || item.external_id}</span>
                  <Badge className="shrink-0 font-mono text-[10px]">v{item.version}</Badge>
                  <Badge className="hidden font-mono text-[10px] uppercase sm:inline-flex">{item.source_format}</Badge>
                </div>
                <div className="mt-1 flex flex-wrap gap-x-2 font-mono text-[10.5px] text-fg-muted">
                  <span className="truncate">{item.external_id}</span>
                  <time dateTime={item.committed_at}>{formatDateTime(item.committed_at)}</time>
                </div>
              </div>
              <ChangeBar item={item} />
              <div className="text-right font-mono text-[10px] tabular-nums text-fg-muted">
                <div className="text-xs font-medium text-delta-reused">{formatPercent(item.diff_summary.reuse_ratio ?? 0)}</div>
                {formatMs(item.diff_summary.timings?.total_ms ?? 0)}
              </div>
              <ArrowRight size={14} className="hidden text-fg-muted sm:block" />
            </Link>
            <Button size="sm" variant="ghost" onClick={() => setPreview(item)}
              title={t("reader.open")} aria-label={`${t("reader.open")} · ${item.external_id} v${item.version}`}>
              <BookOpen size={15} />
            </Button>
          </div>
        ))}
      </div>
      {filtered.length > shown && (
        <div className="border-t border-hairline p-2 text-center">
          <Button size="sm" variant="ghost" onClick={() => setShown(n => n + 15)}>
            {t("studio.moreHistory")} · {shown} / {filtered.length}
          </Button>
        </div>
      )}
      <DocumentPreviewDrawer target={preview && {
        collection, lineageId: preview.lineage_id, version: preview.version, title: preview.title,
      }} onClose={() => setPreview(null)} />
    </Card>
  );
}
