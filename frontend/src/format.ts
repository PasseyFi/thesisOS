export function formatNumber(value: number, digits?: number): string {
  if (digits == null) return value.toLocaleString();
  return value.toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatNav(value: number): string {
  return value.toLocaleString(undefined, { maximumFractionDigits: 0 });
}

export function formatPct(value: number | null, digits = 2): string {
  if (value === null) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${formatNumber(value, digits)}%`;
}

export function formatPrice(value: number | null): string {
  return value === null ? "—" : formatNumber(value, 2);
}

export function formatPlainPct(value: number, digits = 1): string {
  return `${formatNumber(value, digits)}%`;
}

export function formatLocaleTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}
