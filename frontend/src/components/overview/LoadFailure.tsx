import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/primitives";
import { useI18n } from "@/i18n";

export function LoadFailure({ title, error, retry }: {
  title: string; error: Error; retry: () => void;
}) {
  const { t } = useI18n();
  return (
    <div role="alert" className="flex items-center gap-3 rounded-lg border border-hairline bg-card p-4 text-xs">
      <AlertCircle size={16} className="shrink-0 text-delta-shifted" />
      <div className="min-w-0 flex-1">
        <strong>{title}</strong>
        <p className="mt-1 break-words text-fg-muted">{error.message}</p>
      </div>
      <Button variant="secondary" size="sm" onClick={retry}>{t("common.retry")}</Button>
    </div>
  );
}

export function VersionUnavailable({ reset }: { reset: () => void }) {
  const { t } = useI18n();
  return (
    <div role="alert" className="flex flex-wrap items-center justify-center gap-3 p-8 text-sm">
      {t("studio.versionMissing")}
      <Button size="sm" variant="secondary" onClick={reset}>{t("search.modeLatest")}</Button>
    </div>
  );
}
