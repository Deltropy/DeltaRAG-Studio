import { useQueries } from "@tanstack/react-query";
import { api } from "@/api/client";
import { Button } from "@/components/ui/primitives";
import { useI18n } from "@/i18n";

export function compareAttributes(before: Record<string, string>, after: Record<string, string>) {
  const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])].sort();
  return keys.map(field => ({
    field,
    previous: Object.hasOwn(before, field) ? before[field] : undefined,
    current: Object.hasOwn(after, field) ? after[field] : undefined,
  })).filter(row => row.previous !== row.current);
}

export function AttributeDiff({ collection, lineageId, version }: {
  collection: string; lineageId: string; version: number;
}) {
  const { t } = useI18n();
  const results = useQueries({
    queries: (version > 1 ? [version, version - 1] : [version]).map(v => ({
      queryKey: ["version-metadata", collection, lineageId, v],
      queryFn: () => api.versionMetadata(collection, lineageId, v),
      staleTime: Infinity,
    })),
  });
  const failed = results.find(item => item.error);
  if (failed) return (
    <div role="alert" className="flex items-center gap-2 px-4 text-xs">
      {t("studio.attributes")} · {failed.error?.message}
      <Button size="sm" variant="ghost" onClick={() => failed.refetch()}>{t("common.retry")}</Button>
    </div>
  );
  if (results.some(item => item.isPending)) return null;
  const changes = compareAttributes(results[1]?.data ?? {}, results[0].data ?? {});
  if (!changes.length) return null;
  return (
    <details className="shrink-0 border-b border-hairline bg-sidebar/40 px-4 py-2 text-xs">
      <summary className="cursor-pointer font-medium">
        {t("studio.attributes")} · {version > 1 && `v${version - 1} → `}v{version} ({changes.length})
      </summary>
      <div className="mt-2 max-h-[24dvh] divide-y divide-hairline overflow-auto">
        {changes.map(({ field, previous, current }) => (
          <div className="grid grid-cols-[1fr_2fr_2fr] gap-3 break-all py-1.5" key={field}>
            <code>{field}</code>
            <del className="text-delta-expired">{previous !== undefined ? "− " + previous : ""}</del>
            <ins className="text-delta-reused no-underline">{current !== undefined ? "+ " + current : ""}</ins>
          </div>
        ))}
      </div>
    </details>
  );
}
