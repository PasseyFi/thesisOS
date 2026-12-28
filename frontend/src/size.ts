import { formatNumber, formatPlainPct } from "./format";

export const DEFAULT_BOOK_NAV = 100_000;

export function targetShares(
  sizePct: number,
  lastPrice: number | null | undefined,
  nav: number,
): number | null {
  if (lastPrice == null || lastPrice <= 0 || nav <= 0) return null;
  return (sizePct / 100) * nav / lastPrice;
}

export function formatShares(shares: number): string {
  if (Math.abs(shares) >= 100) return formatNumber(shares, 0);
  if (Math.abs(shares) >= 10) return formatNumber(shares, 1);
  return formatNumber(shares, 2);
}

export function formatTargetSize(
  sizePct: number,
  lastPrice: number | null | undefined,
  nav: number,
): string {
  const shares = targetShares(sizePct, lastPrice, nav);
  if (shares == null) return formatPlainPct(sizePct, 1);
  return `${formatPlainPct(sizePct, 1)} (${formatShares(shares)} sh)`;
}
