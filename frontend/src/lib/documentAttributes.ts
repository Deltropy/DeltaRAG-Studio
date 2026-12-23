export type Attribute = { field: string; value: string };

export function attributeRows(data: Record<string, string> = {}): Attribute[] {
  return Object.entries(data).map(([field, value]) => ({ field, value }));
}

export function compileAttributes(rows: Attribute[]): Record<string, string> | null {
  if (rows.length > 32) return null;
  const result: Record<string, string> = Object.create(null);
  for (const row of rows) {
    const field = row.field.trim();
    const value = row.value.trim();
    if (!/^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(field) || field in result ||
        !value || Array.from(value).length > 200 || Array.from(value).some(c => c.charCodeAt(0) < 32)) {
      return null;
    }
    result[field] = value;
  }
  return result;
}

export function sameAttributes(rows: Attribute[], baseline: Attribute[]) {
  const current = compileAttributes(rows);
  const saved = compileAttributes(baseline);
  return !!current && !!saved && rows.length === baseline.length &&
    Object.keys(saved).every(key => current[key] === saved[key]);
}
