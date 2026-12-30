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

export function displayObservablesCopy(value: string): string {
  return value
    .replaceAll("Price Watchtower", "Price observables")
    .replaceAll("Watchtower agent", "Observables agent")
    .replaceAll("watchtower agent", "observables agent")
    .replaceAll("Scheduled Watchtower", "Scheduled Observables agent")
    .replaceAll("Watchtower", "Observables agent");
}

export function displayChangelogActor(actor: string): string {
  return actor === "watchtower" ? "observables" : actor;
}

export function displayChangelogAction(action: string): string {
  return action === "watchtower_run" ? "observables_run" : action;
}

export function displayRoutineKind(kind: string): string {
  if (kind === "price_watchtower") return "price_observables";
  if (kind === "full_watchtower") return "full_observables";
  return kind;
}

export function formatLocaleTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

export function formatCheckedAgo(value: string | null): string {
  if (!value) return "Not checked";
  const then = new Date(value).getTime();
  if (Number.isNaN(then)) return value;
  const minutes = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (minutes < 1) return "Checked just now";
  if (minutes < 60) return `Checked ${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `Checked ${hours}h ago`;
  return `Checked ${Math.round(hours / 24)}d ago`;
}
