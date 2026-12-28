import type { AssetCategory } from "./types";

const BOND_TICKERS = new Set([
  "TLT",
  "TLH",
  "TMF",
  "EDV",
  "VGLT",
  "SPTL",
  "TBT",
  "IEF",
  "IEI",
  "SHY",
  "SHV",
  "BIL",
  "SGOV",
  "VGSH",
  "VGIT",
  "GOVT",
  "TIP",
  "LQD",
  "HYG",
  "JNK",
  "BND",
  "AGG",
]);

const METAL_TICKERS = new Set([
  "GLD",
  "IAU",
  "SGOL",
  "SLV",
  "SIVR",
  "PPLT",
  "PALL",
  "GDX",
  "GDXJ",
  "SIL",
  "COPX",
  "CPER",
  "FCX",
  "SCCO",
  "NEM",
  "GOLD",
  "AEM",
  "WPM",
  "AA",
]);

const MISC_TICKERS = new Set([
  "UUP",
  "UDN",
  "DBC",
  "PDBC",
  "GSG",
  "USO",
  "UNG",
  "IBIT",
  "FBTC",
  "GBTC",
  "BITO",
  "ETHE",
  "VXX",
  "UVXY",
  "SVXY",
]);

export const ASSET_CATEGORIES: AssetCategory[] = ["stock", "metals", "bonds", "misc"];

export function inferAssetCategory(ticker: string): AssetCategory {
  const symbol = ticker.trim().toUpperCase();
  if (!symbol) return "misc";
  if (BOND_TICKERS.has(symbol)) return "bonds";
  if (METAL_TICKERS.has(symbol)) return "metals";
  if (MISC_TICKERS.has(symbol)) return "misc";
  return "stock";
}
