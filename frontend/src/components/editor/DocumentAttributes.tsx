import { Plus, X } from "lucide-react";
import { Button, Input } from "@/components/ui/primitives";
import { useI18n } from "@/i18n";
import { compileAttributes, type Attribute } from "@/lib/documentAttributes";

export function DocumentAttributes({ rows, update, disabled, creating, clearing }: {
  rows: Attribute[];
  update: (rows: Attribute[]) => void;
  disabled: boolean;
  creating?: boolean;
  clearing?: boolean;
}) {
  const { t } = useI18n();
  const invalid = !compileAttributes(rows);
  const patch = (index: number, change: Partial<Attribute>) =>
    update(rows.map((row, i) => i === index ? { ...row, ...change } : row));
  return (
    <div className="mb-2 shrink-0 rounded-lg border border-hairline bg-sidebar/40 px-3 py-2 text-xs">
      <details className="group">
        <summary className="cursor-pointer font-medium">
          {t("studio.attributes")} · {rows.length} / 32
        </summary>
        <div className="mt-2 max-h-[28dvh] space-y-2 overflow-auto">
          <p className="text-[11px] leading-relaxed text-fg-muted">{t("studio.attrHelp")}</p>
          {creating && <p className="text-fg-secondary">{t("studio.createOnly")}</p>}
          {rows.map((row, i) => (
            <div key={i} className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)_auto] items-center gap-2">
              <Input value={row.field} placeholder={t("studio.field")} aria-label={t("studio.field")}
                disabled={disabled} onChange={e => patch(i, { field: e.target.value })} />
              <Input value={row.value} placeholder={t("studio.value")} aria-label={t("studio.value")}
                disabled={disabled} onChange={e => patch(i, { value: e.target.value })} />
              <Button type="button" size="sm" variant="ghost" disabled={disabled}
                aria-label={t("studio.removeField")} onClick={() => update(rows.filter((_, n) => n !== i))}>
                <X size={14} />
              </Button>
            </div>
          ))}
          <Button type="button" size="sm" variant="secondary" disabled={disabled || rows.length >= 32}
            onClick={() => update([...rows, { field: "", value: "" }])}>
            <Plus size={14} />{t("studio.addField")}
          </Button>
        </div>
      </details>
      {(invalid || clearing) && <p role="status" className="mt-1 text-delta-shifted">
        {t(invalid ? "studio.invalid" : "studio.clearing")}
      </p>}
    </div>
  );
}
