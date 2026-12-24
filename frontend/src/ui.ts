export const pageTitle = "text-2xl font-semibold tracking-tight";
export const pageLead = "mt-1 text-sm text-muted";
export const sectionTitle = "text-base font-semibold tracking-tight";

export const field =
  "h-9 w-full rounded-md border border-line bg-surface px-3 text-sm shadow-xs outline-none placeholder:text-muted focus-visible:ring-[3px] focus-visible:ring-ink/10 disabled:opacity-50";
export const textarea =
  "min-h-20 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm shadow-xs outline-none placeholder:text-muted focus-visible:ring-[3px] focus-visible:ring-ink/10 disabled:opacity-50";

const btnBase =
  "inline-flex h-9 items-center justify-center gap-2 rounded-md px-3 text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50";

export const btnPrimary = `${btnBase} bg-slate text-paper shadow-xs hover:bg-slate/90`;
export const btnOutline = `${btnBase} border border-line bg-surface shadow-xs hover:bg-hover`;
export const btnGhost = `${btnBase} hover:bg-hover`;
export const btnDanger = `${btnBase} border border-crimson bg-surface text-crimson shadow-xs hover:bg-crimson/10`;
export const btnSm = "h-8 px-2.5 text-xs";
export const tabList = "inline-flex flex-wrap items-center gap-1 rounded-lg bg-hover p-1";
export const tabTrigger =
  "inline-flex h-8 items-center rounded-md px-3 text-sm font-medium text-muted transition-colors hover:text-ink";
export const tabTriggerActive = "bg-surface text-ink shadow-xs";
