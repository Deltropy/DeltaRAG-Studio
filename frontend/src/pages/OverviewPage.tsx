import { RecentUpdates } from "@/components/overview/RecentUpdates";
import { LoadFailure } from "@/components/overview/LoadFailure";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Database,
  Download,
  FileDiff,
  GitBranch,
  HardDrive,
  Layers,
  Loader2,
  MessageSquare,
  RefreshCw,
  Search,
  Zap,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api } from "@/api/client";
import type { SampleDatasetInfo } from "@/api/types";
import { DatasetCard, resolveDatasetCategory } from "@/components/overview/DatasetCard";
import {
  Badge,
  Button,
  Card,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/primitives";
import { AsciiRefraction } from "@/components/ui/AsciiRefraction";
import {
  CardGridSkeleton,
  KpiCardsSkeleton,
  TableRowsSkeleton,
} from "@/components/ui/Skeleton";
import { useI18n } from "@/i18n";
import { cn, formatBytes, formatMs, formatPercent } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

type DatasetCategoryFilter = "all" | "dynamic" | "static";

export function OverviewPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { locale, t } = useI18n();
  const useZhCopy = locale === "zh" || locale === "zh-TW";
  const { activeCollection, openUploadModal } = useWorkspaceStore();
  const { loaded, initialized, demoMode, currentUser } = useAuthStore();
  const canWrite = loaded && !demoMode && (!initialized || currentUser?.permissions.includes("docs:write"));
  const [datasetsOpen, setDatasetsOpen] = useState(false);
  const [datasetFilter, setDatasetFilter] = useState<DatasetCategoryFilter>("all");
  const [importingId, setImportingId] = useState<string | null>(null);

  const { data: collections = [], isLoading: collectionsLoading,
    error: collectionsError, refetch: reloadCollections } = useQuery({
    queryKey: ["collections"],
    queryFn: api.listCollections,
  });

  const { data: commits = [], isLoading: commitsLoading,
    error: commitsError, refetch: reloadCommits, isFetching: refreshing } = useQuery({
    queryKey: ["commits", activeCollection, 100],
    queryFn: () => api.listCommits(activeCollection, 100),
  });

  const { data: health, isLoading: healthLoading,
    error: healthError, refetch: reloadHealth } = useQuery({
    queryKey: ["system-health"],
    queryFn: () => api.getHealth(false),
  });

  const { data: datasets = [], isLoading: datasetsLoading,
    error: datasetsError, refetch: reloadDatasets } = useQuery({
    queryKey: ["sample-datasets"],
    queryFn: api.listSampleDatasets,
    enabled: !!canWrite && (datasetsOpen || (!commitsLoading && !commitsError && commits.length === 0)),
  });

  const { dynamicDatasets, staticDatasets, availableDynamic, availableStatic, availableDatasets } =
    useMemo(() => {
      const dynamic: SampleDatasetInfo[] = [];
      const staticList: SampleDatasetInfo[] = [];
      for (const ds of datasets) {
        if (resolveDatasetCategory(ds) === "dynamic") dynamic.push(ds);
        else staticList.push(ds);
      }
      return {
        dynamicDatasets: dynamic,
        staticDatasets: staticList,
        availableDynamic: dynamic.filter((d) => !d.unavailable_reason),
        availableStatic: staticList.filter((d) => !d.unavailable_reason),
        availableDatasets: datasets.filter((d) => !d.unavailable_reason),
      };
    }, [datasets]);

  const canCompact = loaded && !demoMode && (!initialized ||
    (currentUser?.permissions.includes("collections:write") &&
      (health?.storage_backend !== "postgres" || currentUser.role === "admin")));

  const refreshCollection = () => {
    for (const key of ["commits", "documents", "versions", "reader-tree", "browse-tree", "tree-diff", "collection-visualize"]) {
      qc.invalidateQueries({ queryKey: [key, activeCollection] });
    }
    qc.invalidateQueries({ queryKey: ["collections"] });
    qc.invalidateQueries({ queryKey: ["system-health"] });
  };

  const handleImportDataset = async (datasetId: string, displayName: string) => {
    if (!canWrite || importingId) return;
    setImportingId(datasetId);
    try {
      const receipts = await api.seedDemo(activeCollection, datasetId);
      qc.invalidateQueries({ queryKey: ["sample-datasets"] });
      refreshCollection();
      toast.success(t("datasets.imported", { name: displayName, count: receipts.length }));
      setDatasetsOpen(false);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err));
    } finally {
      setImportingId(null);
    }
  };

  const compactMutation = useMutation({
    mutationFn: () => api.compactCollection(activeCollection),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["collections"] });
      toast.success(t("overview.compacted", { ms: formatMs(res.elapsed_ms) }));
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const col = collections.find((c) => c.name === activeCollection);
  const churnRatio =
    col && col.active_chunks > 0 ? col.churn_deletes / col.active_chunks : 0;

  const avgReuseRatio = (() => {
    if (col && col.avg_reuse_ratio !== undefined) {
      return col.avg_reuse_ratio;
    }
    const incremental = commits.filter((c) => c.version > 1);
    if (incremental.length > 0) {
      const sum = incremental.reduce(
        (acc, c) => acc + (c.diff_summary?.reuse_ratio ?? 0),
        0,
      );
      return sum / incremental.length;
    }
    const cached = commits.filter((c) => (c.diff_summary?.reuse_ratio ?? 0) > 0);
    if (cached.length > 0) {
      const sum = commits.reduce(
        (acc, c) => acc + (c.diff_summary?.reuse_ratio ?? 0),
        0,
      );
      return sum / commits.length;
    }
    return commits.length > 0 ? 0 : null;
  })();

  const reuseScope =
    col?.reuse_scope ??
    (commits.some((c) => c.version > 1)
      ? "incremental"
      : commits.some((c) => (c.diff_summary?.reuse_ratio ?? 0) > 0)
        ? "cache"
        : "none");
  const reuseTitle =
    reuseScope === "cache" ? t("overview.kpiReuseCacheTitle") : t("overview.kpiReuse");
  const reuseDetailText =
    reuseScope === "incremental"
      ? t("overview.kpiReuseIncremental", {
          count: col?.incremental_commits ?? commits.filter((c) => c.version > 1).length,
        })
      : reuseScope === "cache"
        ? t("overview.kpiReuseCache", { count: col?.total_commits ?? commits.length })
        : (col?.total_commits ?? commits.length) > 0
          ? t("overview.kpiReuseInitialOnly")
          : t("overview.kpiZeroLlm");

  const renderDatasetSections = () => {
    if (datasetsError) return <LoadFailure title={t("datasets.title")} error={datasetsError} retry={() => reloadDatasets()} />;
    if (datasetsLoading) {
      return <CardGridSkeleton count={4} colsClassName="grid-cols-1 gap-3 sm:grid-cols-2" />;
    }
    const showDynamic = datasetFilter === "all" || datasetFilter === "dynamic";
    const showStatic = datasetFilter === "all" || datasetFilter === "static";
    return (
      <div className="space-y-5">
        {/* Filter Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex rounded-lg border border-hairline bg-sidebar p-0.5 text-xs">
            {(
              [
                { id: "all", label: t("datasets.filterAll"), count: datasets.length },
                { id: "dynamic", label: t("datasets.categoryDynamic"), count: dynamicDatasets.length },
                { id: "static", label: t("datasets.categoryStatic"), count: staticDatasets.length },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setDatasetFilter(tab.id)}
                className={cn(
                  "inline-flex cursor-pointer items-center gap-1.5 rounded-[6px] px-2.5 py-1 text-[11.5px] font-medium transition-colors",
                  datasetFilter === tab.id
                    ? "bg-card text-fg shadow-2xs"
                    : "text-fg-muted hover:text-fg",
                )}
              >
                <span>{tab.label}</span>
                <span className="font-mono text-[10px] opacity-70">{tab.count}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Dynamic Datasets (Multi-Version Evolution) */}
        {showDynamic && dynamicDatasets.length > 0 && (
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-fg">
                  <GitBranch className="h-3.5 w-3.5 text-delta-reused" />
                  <span>{t("datasets.categoryDynamic")}</span>
                  <Badge className="border-delta-reused/35 bg-delta-reused/10 font-mono text-[10px] text-delta-reused">
                    {dynamicDatasets.length}
                  </Badge>
                </div>
                <p className="text-[11px] text-fg-muted">{t("datasets.categoryDynamicDesc")}</p>
              </div>
              {canWrite && (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={importingId !== null || availableDynamic.length === 0}
                  onClick={() => handleImportDataset("dynamic", t("datasets.importDynamic"))}
                >
                  {importingId === "dynamic" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Download className="h-3.5 w-3.5" />
                  )}
                  {t("datasets.importDynamic")}
                </Button>
              )}
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {dynamicDatasets.map((ds) => (
                <DatasetCard
                  key={ds.id}
                  dataset={ds}
                  locale={locale}
                  importing={importingId === ds.id}
                  disabled={importingId !== null}
                  onImport={() =>
                    handleImportDataset(ds.id, useZhCopy ? ds.title_zh : ds.title_en)
                  }
                />
              ))}
            </div>
          </div>
        )}

        {/* Static Datasets (Single-Version Benchmarks) */}
        {showStatic && staticDatasets.length > 0 && (
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-fg">
                  <Layers className="h-3.5 w-3.5 text-fg-secondary" />
                  <span>{t("datasets.categoryStatic")}</span>
                  <Badge className="font-mono text-[10px]">{staticDatasets.length}</Badge>
                </div>
                <p className="text-[11px] text-fg-muted">{t("datasets.categoryStaticDesc")}</p>
              </div>
              {canWrite && (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={importingId !== null || availableStatic.length === 0}
                  onClick={() => handleImportDataset("static", t("datasets.importStatic"))}
                >
                  {importingId === "static" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Download className="h-3.5 w-3.5" />
                  )}
                  {t("datasets.importStatic")}
                </Button>
              )}
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {staticDatasets.map((ds) => (
                <DatasetCard
                  key={ds.id}
                  dataset={ds}
                  locale={locale}
                  importing={importingId === ds.id}
                  disabled={importingId !== null}
                  onImport={() =>
                    handleImportDataset(ds.id, useZhCopy ? ds.title_zh : ds.title_en)
                  }
                />
              ))}
            </div>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="mx-auto w-full max-w-[1440px] space-y-4 sm:space-y-6 px-3.5 py-4 sm:px-6 sm:py-5">
      {/* Adaptive Prism Hero Banner (Light + Dark Native) */}
      <section className="relative overflow-hidden rounded-2xl border border-hairline bg-gradient-to-br from-white via-[#f7f9fd] to-[#eef3fb] text-fg shadow-[0_6px_26px_rgba(15,23,42,0.06)] dark:border-white/10 dark:from-[#090b0f] dark:via-[#06070a] dark:to-[#0c1018] dark:text-white dark:shadow-[0_10px_36px_rgba(0,0,0,0.5)]">
        {/* Subtle Ambient Spectrum Wash */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full opacity-[0.12] dark:opacity-[0.18] blur-[90px]"
          style={{
            background:
              "conic-gradient(from 90deg at 50% 50%, #ef4444, #f59e0b, #10b981, #3b82f6, #8b5cf6, #ef4444)",
          }}
        />
        <div className="grid grid-cols-1 items-center gap-2 sm:gap-4 md:grid-cols-[1.15fr_1fr]">
          <div className="relative z-10 space-y-2.5 sm:space-y-3 p-4 sm:p-7">
            <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-fg dark:text-white">
              {t("overview.heroTitle")}
            </h1>
            <p className="max-w-lg text-xs sm:text-[13px] leading-relaxed text-fg-secondary dark:text-neutral-300">
              {t("overview.subtitle", { collection: activeCollection })}
            </p>
            <div className="flex flex-wrap items-center gap-2 pt-1.5">
              <Button
                type="button"
                variant="primary"
                size="md"
                onClick={() => navigate("/chat")}
                className="rounded-lg px-3.5 text-xs"
              >
                <MessageSquare className="h-3.5 w-3.5" />
                {t("nav.chat")}
              </Button>
              <Button
                type="button"
                variant="secondary"
                size="md"
                onClick={() => navigate("/playground")}
                className="rounded-lg px-3 text-xs dark:border-white/20 dark:bg-white/8 dark:text-white dark:hover:bg-white/15"
              >
                <Search className="h-3.5 w-3.5" />
                {t("overview.goSearch")}
              </Button>
              {canWrite && (
                <Button
                  type="button"
                  variant="ghost"
                  size="md"
                  onClick={() => setDatasetsOpen(true)}
                  className="rounded-lg border border-hairline bg-card/60 px-3 text-xs text-fg-secondary hover:bg-card hover:text-fg dark:border-white/15 dark:bg-transparent dark:text-neutral-200 dark:hover:bg-white/10 dark:hover:text-white"
                >
                  <Download className="h-3.5 w-3.5" />
                  {t("datasets.title")}
                </Button>
              )}
            </div>
          </div>

          <div className="relative z-10 flex items-center justify-center px-4 pb-4 md:py-3 md:pr-6">
            <AsciiRefraction className="h-[150px] w-full max-w-[480px] md:h-[190px]" />
          </div>
        </div>
      </section>

      {/* 4 KPI Cards */}
      {collectionsError ? (
        <LoadFailure title={t("overview.title")} error={collectionsError} retry={() => reloadCollections()} />
      ) : healthError ? (
        <LoadFailure title={t("overview.kpiAssets")} error={healthError} retry={() => reloadHealth()} />
      ) : collectionsLoading || healthLoading ? (
        <KpiCardsSkeleton count={4} />
      ) : !col ? null : (
        <div className="grid grid-cols-2 gap-2.5 sm:gap-3 lg:grid-cols-4">
          <Card className="p-3 sm:p-4">
            <div className="flex items-center justify-between gap-1 text-[11px] sm:text-xs text-fg-muted">
              <span className="truncate">{t("overview.kpiChunks")}</span>
              <Database className="h-3.5 w-3.5 shrink-0" />
            </div>
            <div className="mt-1.5 sm:mt-2 flex flex-wrap items-baseline gap-x-2 font-mono tabular-nums">
              <span className="text-xl sm:text-2xl font-semibold text-fg">
                {col?.active_chunks ?? 0}
              </span>
            </div>
            <div className="mt-1 sm:mt-1.5 text-[10.5px] sm:text-[11px] text-fg-muted leading-snug">
              {t("overview.kpiChunksSub", {
                active: col?.active_chunks ?? 0,
                staged: col?.staged_chunks ?? 0,
                history: col?.history_chunks ?? 0,
              })}
            </div>
            <div className="mt-1 text-[10.5px] sm:text-[11px] text-fg-muted">
              {t("overview.kpiDim", { dim: col.embedding_dim ?? "—" })}
            </div>
          </Card>

          <Card className="p-3 sm:p-4">
            <div className="flex items-center justify-between gap-1 text-[11px] sm:text-xs text-fg-muted">
              <span className="truncate">{reuseTitle}</span>
              <Zap className="h-3.5 w-3.5 shrink-0 text-delta-reused" />
            </div>
            <div className="mt-1.5 sm:mt-2 flex flex-wrap items-baseline gap-x-1.5 font-mono tabular-nums">
              <span className="text-xl sm:text-2xl font-semibold text-delta-reused">
                {avgReuseRatio !== null ? formatPercent(avgReuseRatio) : "—"}
              </span>
              <span className="text-[11px] sm:text-xs text-fg-muted">{t("overview.kpiReuseSub")}</span>
            </div>
            <div className="mt-1.5 sm:mt-2 text-[10.5px] sm:text-[11px] text-fg-muted leading-snug">
              {reuseDetailText}
            </div>
          </Card>

          <Card className="p-3 sm:p-4">
            <div className="flex items-center justify-between gap-1 text-[11px] sm:text-xs text-fg-muted">
              <span className="truncate">{t("overview.kpiAssets")}</span>
              <HardDrive className="h-3.5 w-3.5 shrink-0" />
            </div>
            <div className="mt-1.5 sm:mt-2 flex flex-wrap items-baseline gap-x-1.5 font-mono tabular-nums">
              <span className="text-xl sm:text-2xl font-semibold text-fg">
                {health?.cas_blob_count ?? 0}
              </span>
              <span className="text-[10.5px] sm:text-xs text-fg-muted">
                {t("overview.kpiAssetsUnit")} · {formatBytes(health?.cas_total_bytes ?? 0)}
              </span>
            </div>
            <div className="mt-1.5 sm:mt-2 text-[10.5px] sm:text-[11px] text-fg-muted leading-snug">
              {t("overview.kpiAssetsSub")}
            </div>
          </Card>

          <Card className="p-3 sm:p-4">
            <div className="flex items-center justify-between gap-1 text-[11px] sm:text-xs text-fg-muted">
              <span className="truncate">{t("overview.kpiIndexHealth")}</span>
              {canCompact && (
                <button
                  aria-label={t("overview.compact")}
                  type="button"
                  onClick={() => compactMutation.mutate()}
                  disabled={compactMutation.isPending}
                  className="inline-flex shrink-0 items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium text-fg-secondary hover:bg-muted cursor-pointer"
                >
                  <RefreshCw
                    className={cn("h-3 w-3", compactMutation.isPending && "animate-spin")}
                  />
                  <span className="hidden sm:inline">{t("overview.compact")}</span>
                </button>
              )}
            </div>
            <div className="mt-1.5 sm:mt-2 flex flex-wrap items-baseline gap-x-1.5 font-mono tabular-nums">
              <span
                className={cn(
                  "text-xl sm:text-2xl font-semibold",
                  churnRatio > 0.25 ? "text-delta-inserted" : "text-fg",
                )}
              >
                {formatPercent(Math.min(churnRatio, 1))}
              </span>
              <span className="text-[10.5px] sm:text-xs text-fg-muted">
                {t("overview.deletes", { count: col?.churn_deletes ?? 0 })}
              </span>
            </div>
            <div className="mt-1.5 sm:mt-2 text-[10.5px] sm:text-[11px] text-fg-muted truncate">
              {t("overview.storageBackend", { backend: health?.storage_backend ?? "—" })}
            </div>
          </Card>
        </div>
      )}

      {/* Loading Skeleton OR Empty State OR Recent Updates */}
      {commitsError ? (
        <LoadFailure title={t("overview.recentCommits")} error={commitsError} retry={() => reloadCommits()} />
      ) : commitsLoading ? (
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-hairline px-4 py-3">
            <div className="flex items-center gap-2">
              <FileDiff className="h-4 w-4 text-fg-muted" />
              <h2 className="text-[13px] font-semibold text-fg">
                {t("overview.recentCommits")}
              </h2>
            </div>
          </div>
          <TableRowsSkeleton rows={5} withAvatar={false} />
        </Card>
      ) : !commits.length && !canWrite ? (
        <Card className="p-6 text-center text-sm text-fg-muted">{t("studio.readOnlyEmpty")}</Card>
      ) : commits.length === 0 ? (
        <Card className="p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-fg">{t("overview.emptyTitle")}</h2>
              <p className="mt-1 text-xs text-fg-muted">{t("overview.emptyDesc")}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" onClick={() => openUploadModal()}>
                {t("overview.uploadOwn")}
              </Button>
              <Button
                variant="primary"
                size="sm"
                disabled={importingId !== null || availableDatasets.length === 0}
                onClick={() => handleImportDataset("all", t("datasets.importAll"))}
              >
                {importingId === "all" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Download className="h-3.5 w-3.5" />
                )}
                {t("datasets.importAll")}
              </Button>
            </div>
          </div>

          {renderDatasetSections()}
        </Card>
      ) : (
        <RecentUpdates key={activeCollection} collection={activeCollection} commits={commits}
          refreshing={refreshing} refresh={refreshCollection} />
      )}

      {/* Sample Datasets Modal — Bounded height with pinned header/footer & scrollable body */}
      <Dialog open={!!canWrite && datasetsOpen} onOpenChange={setDatasetsOpen}>
        <DialogContent className="max-w-3xl flex flex-col overflow-hidden p-0">
          <div className="shrink-0 border-b border-hairline px-4 sm:px-5 pt-4 sm:pt-5 pb-3 sm:pb-3.5 pr-11">
            <DialogHeader className="mb-0">
              <DialogTitle>{t("datasets.title")}</DialogTitle>
              <DialogDescription>{t("datasets.subtitle")}</DialogDescription>
            </DialogHeader>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto px-4 sm:px-5 py-4">
            {renderDatasetSections()}
          </div>

          <div className="shrink-0 flex flex-wrap items-center justify-between gap-2 border-t border-hairline bg-sidebar/40 px-4 sm:px-5 py-3 sm:py-3.5">
            <span className="text-[11px] text-fg-muted font-mono">
              {t("datasets.availableSummary", {
                total: availableDatasets.length,
                dynamic: availableDynamic.length,
                static: availableStatic.length,
              })}
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="ghost" onClick={() => setDatasetsOpen(false)}>
                {t("shell.cancel")}
              </Button>
              <Button
                variant="primary"
                disabled={importingId !== null || availableDatasets.length === 0}
                onClick={() => handleImportDataset("all", t("datasets.importAll"))}
              >
                {importingId === "all" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Download className="h-3.5 w-3.5" />
                )}
                {t("datasets.importAll")}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
