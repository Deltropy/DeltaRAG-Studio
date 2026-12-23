import { Download, Pin, PinOff } from "lucide-react";
import { useState } from "react";
import type { DocumentSectionChanges, SearchResponse } from "@/api/types";
import { Button, Card } from "@/components/ui/primitives";
import { useI18n } from "@/i18n";
import { formatMs } from "@/lib/utils";
import type { DocumentReaderTarget } from "@/components/documents/DocumentReaderPanel";

export type Run = { result: SearchResponse; request: object; timestamp: string; document?: string };

export function compareHits(before: SearchResponse, after: SearchResponse) {
  const ids = (res: SearchResponse) => new Set(res.hits.map(({ chunk }) =>
    JSON.stringify([chunk.lineage_id, chunk.version, chunk.chunk_id])));
  const a = ids(before);
  const b = ids(after);
  const shared = [...a].filter(id => b.has(id)).length;
  return { shared, added: b.size - shared, removed: a.size - shared };
}

function download(current: Run, baseline: Run | null) {
  const blob = new Blob([JSON.stringify({ current, baseline }, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `studio-${current.timestamp.replace(/:/g, "-")}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export function RunReview({ current, baseline, pin }: {
  current: Run; baseline: Run | null; pin: (run: Run | null) => void;
}) {
  const { t } = useI18n();
  const diff = baseline && compareHits(baseline.result, current.result);
  const label = (run: Run) => [run.document || t("search.diffAllDocuments"), run.result.query,
    run.result.temporal_mode, run.result.fusion_mode, formatMs(run.result.timings.total_ms)].filter(Boolean).join(" · ");
  return (
    <Card className="space-y-2 p-3 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <details className="min-w-0 flex-auto basis-52">
          <summary className="cursor-pointer break-words font-medium">{label(current)}</summary>
          <pre className="mt-2 whitespace-pre-wrap break-all">{JSON.stringify(current.request, null, 2)}</pre>
        </details>
        <Button size="sm" variant="secondary" onClick={() => pin(baseline ? null : current)}>
          {baseline ? <PinOff size={13} /> : <Pin size={13} />}{t(baseline ? "studio.unpin" : "studio.pin")}
        </Button>
        <Button size="sm" variant="secondary" onClick={() => download(current, baseline)}>
          <Download size={13} />{t("studio.export")} JSON
        </Button>
      </div>
      {baseline && diff && (
        <div className="flex flex-wrap items-center gap-3 border-t border-hairline pt-2 text-fg-secondary">
          <details className="min-w-0 flex-auto basis-52">
            <summary className="cursor-pointer break-words">A · {label(baseline)}</summary>
            <pre className="whitespace-pre-wrap break-all">{JSON.stringify(baseline.request, null, 2)}</pre>
          </details>
          <span>{t("studio.shared")} {diff.shared}</span>
          <span className="font-mono">+{diff.added} / −{diff.removed}</span>
        </div>
      )}
    </Card>
  );
}

export function ChangeReview({ data, collection, preview }: {
  data: DocumentSectionChanges; collection: string; preview: (target: DocumentReaderTarget) => void;
}) {
  const { t } = useI18n();
  const [limit, setLimit] = useState(8);
  return (
    <Card className="space-y-2 p-3">
      <p className="text-xs font-medium">{t("search.sectionChanges")} · v{data.version_a} → v{data.version_b}
        {" · "}{Math.min(limit, data.changes.length)} / {data.total_changes}</p>
      {!data.changes.length && <p className="text-xs text-fg-muted">{t("search.noSectionChanges")}</p>}
      <ul className="divide-y divide-hairline">
        {data.changes.slice(0, limit).map((change, i) => (
          <li key={i} className="flex flex-wrap items-center gap-2 py-1 text-xs">
            <span className="font-mono uppercase text-fg-muted">{change.change_type}</span>
            <span className="min-w-0 flex-1 break-words">{change.previous_section_path && change.previous_section_path + " → "}{change.section_path}</span>
            {([true, false]).map(old => {
              if (change.change_type === (old ? "added" : "removed")) return null;
              const version = old ? data.version_a : data.version_b;
              const page = old ? change.page_a : change.page_b;
              return <Button key={version} size="sm" variant="secondary" onClick={() => preview({
                collection, version, lineageId: data.lineage_id, title: data.external_id,
                sectionPath: old ? change.previous_section_path || change.section_path : change.section_path,
              })}>v{version}{page != null && ` · p.${page}`}</Button>;
            })}
          </li>
        ))}
      </ul>
      {limit < data.changes.length &&
        <Button size="sm" variant="secondary" onClick={() => setLimit(data.changes.length)}>
          {t("search.sectionChanges")} +{data.changes.length - limit}
        </Button>}
    </Card>
  );
}
