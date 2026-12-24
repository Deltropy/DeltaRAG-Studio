import { useMutation, useQuery } from "@tanstack/react-query";
import {
  BookOpen,
  Check,
  Clock,
  Code2,
  Copy,
  History,
  ImagePlus,
  LayoutList,
  Loader2,
  Search,
  ShieldCheck,
  X,
  Zap,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { DocumentScope } from "@/components/search/DocumentScope";
import { MetadataFilters, compileFilters, type Filter } from "@/components/search/MetadataFilters";
import { RunReview, ChangeReview, type Run } from "@/components/search/RunReview";
import { api } from "@/api/client";
import type {
  FusionMode,
  SearchHit,
  SearchLatencyMode,
  SearchResponse,
  SearchTemporalMode,
} from "@/api/types";
import { MarkdownRenderer } from "@/components/chat/MarkdownRenderer";
import { VisualRegionCanvas } from "@/components/diff/VisualRegionCanvas";
import {
  DocumentPreviewDrawer,
  type DocumentReaderTarget,
} from "@/components/documents/DocumentReaderPanel";
import { PrismRetrievalFlow } from "@/components/search/PrismRetrievalFlow";
import { Switch } from "@/components/ui/Switch";
import { OptionSelect } from "@/components/ui/OptionSelect";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import { useI18n } from "@/i18n";
import { cn, copyToClipboard, formatDateTime, formatMs } from "@/lib/utils";
import { useWorkspaceStore } from "@/stores/workspaceStore";

function SearchResultCard({
  hit,
  rank,
  onPreviewDoc,
}: {
  hit: SearchHit;
  rank: number;
  onPreviewDoc: (hit: SearchHit) => void;
}) {
  const { t } = useI18n();
  const [showRaw, setShowRaw] = useState(false);
  const [copied, setCopied] = useState(false);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
    };
  }, []);

  const copyEnvelope = async () => {
    const ok = await copyToClipboard(hit.context_envelope);
    if (!ok) return;
    setCopied(true);
    if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
    copyTimerRef.current = window.setTimeout(() => setCopied(false), 1500);
  };

  const statusLabel =
    hit.chunk.status === "CURRENT"
      ? t("search.statusCurrent")
      : hit.chunk.status === "STAGED"
        ? t("search.statusStaged")
        : t("search.statusSuperseded");

  return (
    <Card className="p-3.5 sm:p-4 space-y-3">
      {/* Header Row */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          <span className="font-mono text-xs font-semibold text-fg-muted">#{rank}</span>
          <span className="text-[13px] font-semibold text-fg break-words">
            {hit.chunk.doc_title || hit.chunk.external_id}
          </span>
          <Badge className="font-mono text-[10px]">v{hit.chunk.version}</Badge>
          <Badge
            className={cn(
              "text-[10px]",
              hit.chunk.status === "CURRENT"
                ? "border-delta-reused/30 bg-delta-reused/10 text-delta-reused"
                : "border-delta-inserted/30 bg-delta-inserted/10 text-delta-inserted",
            )}
          >
            {statusLabel}
          </Badge>
          {hit.chunk.section_path && (
            <span className="text-xs text-fg-muted truncate max-w-full sm:max-w-[280px]">
              · {hit.chunk.section_path}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
          <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-fg-muted tabular-nums">
            {hit.vector_score != null && <span>txt {hit.vector_score.toFixed(3)}</span>}
            {hit.visual_score != null && <span>vis {hit.visual_score.toFixed(3)}</span>}
            {hit.bm25_score != null && <span>bm25 {hit.bm25_score.toFixed(2)}</span>}
            {hit.rerank_score != null && (
              <span className="text-fg font-medium">score {hit.rerank_score.toFixed(3)}</span>
            )}
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => onPreviewDoc(hit)}
            className="h-6 px-2 text-[11px]"
          >
            <BookOpen className="h-3 w-3" />
            {t("reader.open")}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setShowRaw((s) => !s)}
            className="h-6 px-2 text-[11px]"
          >
            {showRaw ? <LayoutList className="h-3 w-3" /> : <Code2 className="h-3 w-3" />}
            {showRaw ? t("search.cardView") : t("search.rawView")}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            aria-label={t("api.copy")}
            onClick={copyEnvelope}
            className="h-6 px-2 text-[11px]"
          >
            {copied ? (
              <Check className="h-3 w-3 text-delta-reused" />
            ) : (
              <Copy className="h-3 w-3" />
            )}
          </Button>
        </div>
      </div>

      {/* Body */}
      {showRaw ? (
        <pre className="overflow-x-auto rounded-md border border-hairline bg-canvas p-3 font-mono text-[11.5px] leading-relaxed text-fg-secondary whitespace-pre-wrap">
          {hit.context_envelope}
        </pre>
      ) : (
        <div className="space-y-3">
          {hit.definitions?.map((item) => (
            <p key={item.chunk_id + item.term} className="text-xs text-fg-secondary">
              <strong>{item.term}</strong> · {item.definition} ({item.section_path} · v{item.version})
            </p>
          ))}
          {hit.chunk.modality === "visual_region" && hit.chunk.blob_uri && (
            <VisualRegionCanvas
              currentUri={hit.chunk.blob_uri}
              caption={hit.chunk.text_content}
            />
          )}
          <MarkdownRenderer
            content={hit.chunk.text_content}
            className="text-[13px] text-fg-secondary"
          />

          {hit.cross_refs && hit.cross_refs.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-fg-muted">{t("search.refs")}</span>
              {hit.cross_refs.map((xr, idx) => (
                <Badge key={idx} className="font-mono text-[10px]">
                  {xr.target_ref_text}
                </Badge>
              ))}
            </div>
          )}

          {hit.evolution_chain.length > 1 && (
            <div className="rounded-md border border-hairline bg-sidebar/50 p-3 space-y-2">
              <div className="text-[11px] font-medium text-fg-muted">
                {t("search.evolutionTitle", { count: hit.evolution_chain.length })}
              </div>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                {hit.evolution_chain.map((ch) => (
                  <div
                    key={ch.chunk_id}
                    className="rounded border border-hairline bg-card p-2.5 text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between font-mono text-[10px]">
                      <span className="font-semibold text-fg">v{ch.version}</span>
                      <span className="text-fg-muted">{formatDateTime(ch.valid_from)}</span>
                    </div>
                    {ch.blob_uri && (
                      <img
                        src={`/${ch.blob_uri}`}
                        alt={`v${ch.version}`}
                        className="max-h-28 w-full rounded border border-hairline bg-canvas object-contain"
                      />
                    )}
                    <p className="text-[11.5px] text-fg-secondary line-clamp-4">
                      {ch.text_content}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

export function SearchPlaygroundPage() {
  const activeCollection = useWorkspaceStore(s => s.activeCollection);
  return <SearchConsole key={activeCollection} activeCollection={activeCollection} />;
}

function SearchConsole({ activeCollection }: { activeCollection: string }) {
  const [params] = useSearchParams();
  const diffDocument = params.get("document") ?? "";
  const [filters, setFilters] = useState<Filter[]>([]);
  const metadata = compileFilters(filters);
  const [baseline, pin] = useState<Run | null>(null);
  const { t } = useI18n();

  const [query, setQuery] = useState("");
  const [temporalMode, setTemporalMode] = useState<SearchTemporalMode>("latest");
  const [latencyMode, setLatencyMode] = useState<SearchLatencyMode>("accurate");
  const [fusionMode, setFusionMode] = useState<FusionMode>();
  const [intentRouting, setIntentRouting] = useState(false);
  const [treeBoost, setTreeBoost] = useState(true);
  const [outlineRerank, setOutlineRerank] = useState(false);
  const [atTime, setAtTime] = useState("");
  const [atTxTime, setAtTxTime] = useState("");
  const [topK, setTopK] = useState(5);
  const [queryImage, setQueryImage] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [previewTarget, setPreviewTarget] = useState<DocumentReaderTarget | null>(null);
  const imgInputRef = useRef<HTMLInputElement>(null);

  const { data: commits = [] } = useQuery({
    queryKey: ["commits", activeCollection, 12],
    queryFn: () => api.listCommits(activeCollection, 12),
  });
  const { data: documents = [], isLoading, error, refetch } = useQuery({
    queryKey: ["documents", activeCollection, "active"],
    queryFn: () => api.listDocuments(activeCollection, false),
    enabled: Boolean(activeCollection),
  });
  const scopedDocument = documents.find((doc) => doc.lineage_id === diffDocument);
  const selectedDiffDocument = scopedDocument && scopedDocument.current_version > 1 ? scopedDocument : undefined;
  function blocked(mode: SearchTemporalMode) {
    if (diffDocument && (!scopedDocument || error)) return isLoading ? "…" : t("studio.scopeError");
    if (mode === "timeline_diff" && diffDocument && (!selectedDiffDocument || queryImage)) return t("studio.needVersions");
    if (filters.length && (queryImage || mode === "timeline_diff" || outlineRerank || intentRouting)) return t("studio.textOnly");
    return metadata === null ? t("studio.invalid") : "";
  }
  const canSearch = !blocked(temporalMode) && Boolean(query.trim() || queryImage || (temporalMode === "timeline_diff" && selectedDiffDocument));

  const searchMutation = useMutation({
    mutationFn: async (override?: {
      query?: string;
      temporal_mode?: SearchTemporalMode;
      at_time?: string | null;
    }) => {
      const q = override?.query ?? query;
      const mode = override?.temporal_mode ?? temporalMode;
      const timestamp = new Date().toISOString();
      const document = scopedDocument?.title || scopedDocument?.external_id;
      const reason = blocked(mode);
      if (reason) throw new Error(reason);
      const pit = override?.at_time !== undefined ? override.at_time : atTime;
      const request = {
        query: q,
        temporal_mode: mode,
        latency_mode: latencyMode,
        fusion_mode: fusionMode,
        tree_boost_enabled: treeBoost,
        at_time: mode === "point_in_time" && pit ? pit : null,
        at_tx_time: mode === "point_in_time" && atTxTime ? atTxTime : null,
        top_k: topK,
      };
      const diff = mode === "timeline_diff" && selectedDiffDocument;
      if (!queryImage && (diff || ((outlineRerank || intentRouting) && mode !== "timeline_diff"))) {
        const options = {
          ...request,
          lineage_id: diff ? selectedDiffDocument.lineage_id : scopedDocument?.lineage_id,
          intent_routing: !diff && intentRouting,
          merge_evidence: !diff,
          outline_rerank: !diff && outlineRerank ? true : undefined,
        };
        const routed = await api.retrieve(activeCollection, options);
        const search: SearchResponse = routed.search ?? {
          collection: activeCollection,
          query: q,
          temporal_mode: mode,
          latency_mode: latencyMode,
          at_time: request.at_time,
          hits: [],
          timings: { embed_ms: 0, recall_ms: 0, rerank_ms: 0, total_ms: routed.latency_ms },
        };
        return { timestamp, document, request: options, result: {
          ...search,
          timings: { ...search.timings, total_ms: routed.latency_ms },
          section_changes: routed.section_changes ?? search.section_changes,
          outline_rerank: routed.outline_rerank,
        } };
      }
      const options = {
        ...request, metadata_filter: metadata ?? undefined,
        lineage_ids: scopedDocument ? [scopedDocument.lineage_id] : undefined,
      };
      const result = await api.search(activeCollection, { ...options, image: queryImage });
      return { result, timestamp, document, request: { ...options, image: queryImage?.name } };
    },
  });
  const run = searchMutation.data;
  const result = run?.result ?? null;

  // Ensure blob preview URL is revoked on unmount or replacement
  useEffect(() => {
    return () => {
      if (imagePreview) URL.revokeObjectURL(imagePreview);
    };
  }, [imagePreview]);

  const attachImage = (f: File) => {
    setQueryImage(f);
    setImagePreview((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return URL.createObjectURL(f);
    });
  };

  const clearImage = () => {
    setQueryImage(null);
    setImagePreview((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  };

  const presetQueries: {
    label: string;
    q: string;
    mode: SearchTemporalMode;
    atTime?: string;
  }[] = [
    { label: t("search.preset1Label"), q: t("search.preset1Query"), mode: "latest" },
    { label: t("search.preset2Label"), q: t("search.preset2Query"), mode: "latest" },
    { label: t("search.preset3Label"), q: t("search.preset3Query"), mode: "timeline_diff" },
    { label: t("search.preset4Label"), q: t("search.preset4Query"), mode: "latest" },
    { label: t("search.preset5Label"), q: t("search.preset5Query"), mode: "timeline_diff" },
    { label: t("search.preset6Label"), q: t("search.preset6Query"), mode: "latest" },
    { label: t("search.preset7Label"), q: t("search.preset7Query"), mode: "point_in_time", atTime: "2024-01-01T00:00:00Z" },
    { label: t("search.preset8Label"), q: t("search.preset8Query"), mode: "latest" },
  ];

  return (
    <div className="mx-auto w-full max-w-[1440px] space-y-4 sm:space-y-5 px-3.5 py-4 sm:px-6 sm:py-5">
      <div>
        <h1 className="text-lg sm:text-xl font-semibold text-fg">{t("search.title")}</h1>
        <p className="mt-0.5 text-xs text-fg-muted">{t("search.subtitle")}</p>
      </div>

      {/* Query Console Card */}
      <Card className="p-3.5 sm:p-4 space-y-3.5">
        <form
          className="flex items-center gap-1.5 sm:gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (canSearch && !searchMutation.isPending) searchMutation.mutate(undefined);
          }}
        >
          <div className="relative min-w-0 flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" />
            <Input
              placeholder={t("search.placeholder")}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="h-9 pl-9 text-base sm:text-[13px]"
            />
          </div>

          <input
            ref={imgInputRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) attachImage(f);
              e.target.value = "";
            }}
          />
          <Button
            type="button"
            variant="secondary"
            size="lg"
            onClick={() => imgInputRef.current?.click()}
            aria-label={t("search.image")}
            title={t("search.imageTitle")}
            className="px-2.5 sm:px-4 shrink-0"
          >
            <ImagePlus className="h-4 w-4" />
            <span className="hidden sm:inline">{t("search.image")}</span>
          </Button>

          <Button
            type="submit"
            variant="primary"
            size="lg"
            disabled={!canSearch || searchMutation.isPending}
            className="px-3 sm:px-4 shrink-0"
          >
            {searchMutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Search className="h-4 w-4" />
            )}
            <span>{t("search.submit")}</span>
          </Button>
        </form>

        {imagePreview && (
          <div className="inline-flex items-center gap-2 rounded-md border border-hairline bg-sidebar p-1.5 pr-2.5">
            <img
              src={imagePreview}
              alt="Query attachment"
              className="h-10 w-10 rounded object-cover"
            />
            <div className="text-xs">
              <div className="font-medium text-fg">{queryImage?.name}</div>
              <div className="text-[10px] text-fg-muted">{t("search.imageAttached")}</div>
            </div>
            <button
              type="button"
              onClick={clearImage}
              className="ml-1 rounded p-0.5 text-fg-muted hover:bg-muted hover:text-fg cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {/* Controls Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 sm:gap-3 border-t border-hairline pt-3">
          <div className="grid w-full grid-cols-3 sm:inline-flex sm:w-auto rounded-md border border-hairline bg-sidebar p-0.5 text-xs">
            {(
              [
                { id: "latest", label: t("search.modeLatest"), icon: ShieldCheck },
                { id: "point_in_time", label: t("search.modePit"), icon: History },
                { id: "timeline_diff", label: t("search.modeTimeline"), icon: Clock },
              ] as const
            ).map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setTemporalMode(id)}
                className={cn(
                  "flex items-center justify-center gap-1 sm:gap-1.5 rounded-[5px] px-2 sm:px-2.5 py-1.5 sm:py-1 font-medium transition-colors cursor-pointer min-w-0",
                  temporalMode === id
                    ? "bg-card text-fg shadow-2xs"
                    : "text-fg-muted hover:text-fg",
                )}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">{label}</span>
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="inline-flex rounded-md border border-hairline bg-sidebar p-0.5 text-[11px]">
              <button type="button" onClick={() => setFusionMode(undefined)}
                className={cn("rounded px-2 py-1 font-medium", !fusionMode && "bg-card text-fg shadow-2xs")}>
                {t("lab.platformDefault")}
              </button>
              <button
                type="button"
                onClick={() => setFusionMode("potas")}
                className={cn(
                  "rounded px-2 py-1 font-medium cursor-pointer",
                  fusionMode === "potas" ? "bg-card text-fg shadow-2xs" : "text-fg-muted",
                )}
              >
                {t("search.fusionPotas")}
              </button>
              <button
                type="button"
                onClick={() => setFusionMode("rrf")}
                className={cn(
                  "rounded px-2 py-1 font-medium cursor-pointer",
                  fusionMode === "rrf" ? "bg-card text-fg shadow-2xs" : "text-fg-muted",
                )}
              >
                {t("search.fusionRrf")}
              </button>
            </div>

            <label className="flex items-center gap-1.5 text-[11px] text-fg-secondary cursor-pointer">
              <Switch
                size="sm"
                checked={treeBoost}
                onChange={(e) => setTreeBoost(e.target.checked)}
              />
              <span>{t("search.tocBoost")}</span>
            </label>
            {temporalMode !== "timeline_diff" && !queryImage && (
              <label className="flex items-center gap-1.5 text-[11px] text-fg-secondary">
                <Switch size="sm" checked={intentRouting} onChange={(e) => setIntentRouting(e.target.checked)} />
                <span>{t("lab.intent_routing_default")}</span>
              </label>
            )}
            {temporalMode !== "timeline_diff" && !queryImage && (
              <label className="flex items-center gap-1.5 text-[11px] text-fg-secondary">
                <Switch size="sm" checked={outlineRerank} onChange={(e) => setOutlineRerank(e.target.checked)} />
                <span>{t("search.outlineRerank")}</span>
              </label>
            )}

            <div className="inline-flex rounded-md border border-hairline bg-sidebar p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => setLatencyMode("accurate")}
                className={cn(
                  "rounded px-2 py-1 font-medium cursor-pointer",
                  latencyMode === "accurate" ? "bg-card text-fg shadow-2xs" : "text-fg-muted",
                )}
              >
                {t("search.accurate")}
              </button>
              <button
                type="button"
                onClick={() => setLatencyMode("fast")}
                className={cn(
                  "inline-flex items-center gap-1 rounded px-2 py-1 font-medium cursor-pointer",
                  latencyMode === "fast" ? "bg-card text-fg shadow-2xs" : "text-fg-muted",
                )}
              >
                <Zap className="h-3 w-3" /> {t("search.fast")}
              </button>
            </div>

            <label className="flex items-center gap-1.5 text-xs text-fg-muted">
              Top
              <OptionSelect
                className="w-16"
                size="sm"
                value={String(topK)}
                onValueChange={(next) => setTopK(Number(next))}
                options={[1, 3, 5, 8, 10, 20, 30].map((k) => ({ value: String(k), label: String(k) }))}
              />
            </label>
          </div>
        </div>

        <DocumentScope documents={documents} temporalMode={temporalMode} hasImage={!!queryImage}
          isLoading={isLoading} retry={error ? () => refetch() : undefined} />
        <MetadataFilters rows={filters} update={setFilters} />
        {blocked(temporalMode) && <p role="status" className="text-xs text-fg-secondary">{blocked(temporalMode)}</p>}
        {searchMutation.error && <p role="alert" className="break-words text-xs text-red-500">{searchMutation.error.message}</p>}

        {/* Point-in-Time Snapshot Picker */}
        {temporalMode === "point_in_time" && (
          <div className="rounded-md border border-hairline bg-sidebar/50 p-3 space-y-2">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <div className="space-y-1">
                <span className="text-[11px] font-medium text-fg-secondary">
                  {t("search.validTime")}
                </span>
                <Input
                  value={atTime}
                  onChange={(e) => setAtTime(e.target.value)}
                  placeholder={t("search.validTimePlaceholder")}
                  className="font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <span className="text-[11px] font-medium text-fg-secondary">
                  {t("search.auditTime")}
                </span>
                <Input
                  value={atTxTime}
                  onChange={(e) => setAtTxTime(e.target.value)}
                  placeholder={t("search.auditTimePlaceholder")}
                  className="font-mono text-xs"
                />
              </div>
            </div>
            {commits.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {commits.map((c) => (
                  <button
                    key={c.version_id}
                    type="button"
                    onClick={() => setAtTime(c.committed_at)}
                    className={cn(
                      "rounded border px-2 py-1 font-mono text-[10px] transition-colors cursor-pointer",
                      atTime === c.committed_at
                        ? "border-delta-shifted bg-delta-shifted/15 text-delta-shifted"
                        : "border-hairline bg-card text-fg-muted hover:text-fg",
                    )}
                  >
                    {c.title.slice(0, 18)} · v{c.version} ({formatDateTime(c.committed_at)})
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Quick Preset Chips (8 rich scenarios across Latest / Point-in-Time / Timeline Diff) */}
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="text-fg-muted">{t("search.try")}</span>
          {presetQueries.map((p) => (
            <button
              key={p.label}
              disabled={searchMutation.isPending || !!blocked(p.mode)}
              title={blocked(p.mode) || p.q}
              type="button"
              onClick={() => {
                setQuery(p.q);
                setTemporalMode(p.mode);
                const fallbackPit =
                  p.mode === "point_in_time"
                    ? p.atTime || atTime || commits[commits.length - 1]?.committed_at || commits[0]?.committed_at || ""
                    : atTime;
                if (p.mode === "point_in_time" && fallbackPit) {
                  setAtTime(fallbackPit);
                }
                searchMutation.mutate({
                  query: p.q,
                  temporal_mode: p.mode,
                  at_time: p.mode === "point_in_time" ? fallbackPit || null : null,
                });
              }}
              className="disabled:opacity-50 disabled:cursor-not-allowed rounded-full border border-hairline bg-sidebar px-2.5 py-0.5 text-fg-secondary hover:border-hairline-strong hover:bg-muted/70 hover:text-fg transition-colors cursor-pointer"
            >
              {p.label}
            </button>
          ))}
        </div>
      </Card>

      {/* DeltaAtlas #3: Optical Prism Multi-Channel Retrieval Ray-Tracing */}
      <PrismRetrievalFlow
        query={result?.query ?? query}
        hasImage={run ? "image" in run.request && Boolean(run.request.image) : Boolean(queryImage)}
        temporalMode={result?.temporal_mode ?? temporalMode}
        fusionMode={result?.fusion_mode ?? fusionMode ?? "potas"}
        treeBoost={result?.tree_boost_enabled ?? treeBoost}
        isSearching={searchMutation.isPending}
        result={result}
      />

      {/* Results */}
      {result && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 px-1 font-mono text-[11px] text-fg-muted tabular-nums">
            <span>{t("search.resultsSummary", { count: result.hits.length })}</span>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span>
                {t("search.embed")} {formatMs(result.timings.embed_ms)}
              </span>
              <span>
                {t("search.recall")} {formatMs(result.timings.recall_ms)}
              </span>
              <span>
                {t("search.rerank")} {formatMs(result.timings.rerank_ms)}
              </span>
              <span className="font-semibold text-fg">
                {t("search.total")} {formatMs(result.timings.total_ms)}
              </span>
            </div>
          </div>

          {run && <RunReview current={run} baseline={baseline} pin={pin} />}
          {result.section_changes && (
            <ChangeReview key={run?.timestamp} data={result.section_changes}
              collection={result.collection} preview={setPreviewTarget} />
          )}

          {result.outline_rerank && (
            <Card className="space-y-2 p-3">
              <p className="text-xs font-medium text-fg">{t("search.outlineRerank")}</p>
              {result.outline_rerank.citations.length ? (
                <ul className="space-y-1">
                  {result.outline_rerank.citations.map((citation) => (
                    <li key={`${citation.lineage_id}-${citation.version}-${citation.section_path}`}>
                      <button type="button" className="text-left text-xs text-fg-secondary hover:underline" onClick={() =>
                        setPreviewTarget({
                          collection: result.collection, lineageId: citation.lineage_id, version: citation.version,
                          sectionPath: citation.section_path, title: citation.title,
                        })
                      }>
                        {citation.section_path} · v{citation.version} · p. {citation.page_num}
                      </button>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-xs text-fg-muted">{t(`search.outlineStatus_${result.outline_rerank.status}`)}</p>}
            </Card>
          )}

          {!!result.evidence_gaps?.length && (
            <Card className="space-y-1 p-3 text-xs" role="status">
              <p>{t("search.evidenceGaps")}</p>
              <p className="break-words font-mono">{result.evidence_gaps.join(" · ")}</p>
            </Card>
          )}

          {result.hits.length === 0 && !result.section_changes ? (
            <Card className="py-10 text-center text-xs text-fg-muted">{t("search.empty")}</Card>
          ) : (
            <div className="space-y-3">
              {result.hits.map((hit, idx) => (
                <SearchResultCard
                  key={hit.chunk.chunk_id}
                  hit={hit}
                  rank={idx + 1}
                  onPreviewDoc={(h) =>
                    setPreviewTarget({
                      collection: activeCollection,
                      lineageId: h.chunk.lineage_id,
                      version: h.chunk.version,
                      sectionPath: h.chunk.section_path,
                      title: h.chunk.doc_title || h.chunk.external_id,
                    })
                  }
                />
              ))}
            </div>
          )}
        </div>
      )}

      <DocumentPreviewDrawer target={previewTarget} onClose={() => setPreviewTarget(null)} />
    </div>
  );
}
