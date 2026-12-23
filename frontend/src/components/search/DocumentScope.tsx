import { useSearchParams } from "react-router-dom";
import type { DocLineage, SearchTemporalMode } from "@/api/types";
import { OptionSelect } from "@/components/ui/OptionSelect";
import { Button } from "@/components/ui/primitives";
import { useI18n } from "@/i18n";

export function DocumentScope({ documents, temporalMode, hasImage, isLoading, retry }: {
  documents: DocLineage[];
  temporalMode: SearchTemporalMode;
  hasImage: boolean;
  isLoading: boolean;
  retry?: () => void;
}) {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const diffDocument = params.get("document") ?? "";
  const missing = diffDocument && !documents.some(doc => doc.lineage_id === diffDocument);
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-fg-secondary">
      {t(temporalMode === "timeline_diff" ? "search.diffDocument" : "lab.documentScope")}
      <OptionSelect
        className="w-full sm:w-72" size="sm" ariaLabel={t("lab.documentScope")}
        value={diffDocument || "all"}
        onValueChange={value => {
          const next = new URLSearchParams(params);
          if (value === "all") next.delete("document");
          else next.set("document", value);
          setParams(next, { replace: true });
        }}
        options={[
          { value: "all", label: t("search.diffAllDocuments") },
          ...(missing ? [{ value: diffDocument, label: isLoading ? "…" : t("studio.scopeError"), disabled: true }] : []),
          ...documents.map(doc => ({
            value: doc.lineage_id, label: doc.title || doc.external_id,
            description: doc.external_id + " · v" + doc.current_version,
            disabled: temporalMode === "timeline_diff" && (doc.current_version < 2 || hasImage),
          })),
        ]}
      />
      {retry && <Button variant="secondary" size="sm" onClick={retry}>{t("common.retry")}</Button>}
    </div>
  );
}
