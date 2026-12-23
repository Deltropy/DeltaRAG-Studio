import { Plus, X } from "lucide-react";
import { Button, Input } from "@/components/ui/primitives";
import { useI18n } from "@/i18n";

export type Filter = { field: string; op: "eq" | "in" | "date"; value: string; end: string };

export function compileFilters(rows: Filter[]) {
  if (!rows.length) return undefined;
  const result: Record<string, Record<string, string | string[]>> = Object.create(null);
  for (const row of rows) {
    const key = row.field.trim();
    const value = row.value.trim();
    if (!/^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(key) || key in result) return null;
    if (row.op === "date") {
      if ((!value && !row.end) || (value && row.end && value >= row.end)) return null;
      result[key] = { ...(value && { gte: value }), ...(row.end && { lt: row.end }) };
    } else {
      const values = row.op === "in" ? value.split(/[,，]/).map(s => s.trim()) : [value];
      if (values.length > 32 || values.some(v => !v || Array.from(v).length > 200)) return null;
      result[key] = row.op === "eq" ? { eq: value } : { in: values };
    }
  }
  return result;
}

export function MetadataFilters({ rows, update }: { rows: Filter[]; update: (next: Filter[]) => void }) {
  const { t } = useI18n();
  const patch = (i: number, change: Partial<Filter>) =>
    update(rows.map((row, index) => i === index ? { ...row, ...change } : row));
  return (
    <div className="space-y-2 text-xs">
      <div className="flex items-center gap-2 text-fg-secondary">
        {t("studio.metadata")}
        <Button size="sm" variant="ghost" disabled={rows.length >= 16}
          onClick={() => update([...rows, { field: "", op: "eq", value: "", end: "" }])}>
          <Plus size={13} />{t("studio.add")}
        </Button>
        {!!rows.length && <Button size="sm" variant="ghost" onClick={() => update([])}>{t("studio.reset")}</Button>}
      </div>
      {rows.map((row, i) => (
        <div key={i} className="flex flex-wrap items-center gap-2 rounded-md border border-hairline bg-sidebar/50 p-2">
          <Input className="w-36 grow" placeholder={t("studio.field")} aria-label={t("studio.field")}
            value={row.field} onChange={e => patch(i, { field: e.target.value })} />
          <select className="h-8 rounded border border-hairline bg-card px-2" value={row.op}
            aria-label={t("studio.metadata")} onChange={e => patch(i, { op: e.target.value as Filter["op"], value: "", end: "" })}>
            <option value="eq">=</option><option value="in">IN</option>
            <option value="date">{t("studio.date")}</option>
          </select>
          {row.op === "date" ? <>
            <label className="flex items-center gap-1">≥<Input type="date" value={row.value}
              onChange={e => patch(i, { value: e.target.value })} /></label>
            <label className="flex items-center gap-1">&lt;<Input type="date" value={row.end}
              onChange={e => patch(i, { end: e.target.value })} /></label>
          </> : <Input className="w-40 grow" aria-label={t("studio.value")}
            placeholder={row.op === "in" ? "A, B, C" : t("studio.value")}
            value={row.value} onChange={e => patch(i, { value: e.target.value })} />}
          <Button size="sm" variant="ghost" aria-label={t("studio.remove")}
            onClick={() => update(rows.filter((_, n) => n !== i))}><X size={14} /></Button>
        </div>
      ))}
    </div>
  );
}
