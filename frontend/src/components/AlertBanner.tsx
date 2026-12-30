import { AlertCircle, CheckCircle2, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

interface AlertBannerProps {
  tone: "destructive" | "warning" | "success";
  title?: string;
  children: ReactNode;
  action?: ReactNode;
}

const TONE_CLASS = {
  destructive: "border-crimson/30 bg-crimson/8",
  warning: "border-amber/30 bg-amber/8",
  success: "border-forest/30 bg-forest/8",
} as const;

const TONE_ACCENT = {
  destructive: "text-crimson",
  warning: "text-amber",
  success: "text-forest",
} as const;

export function AlertBanner({ tone, title, children, action }: AlertBannerProps) {
  const Icon = tone === "destructive" ? AlertCircle : tone === "warning" ? TriangleAlert : CheckCircle2;
  return (
    <div
      role={tone === "destructive" ? "alert" : "status"}
      className={`flex flex-wrap items-start justify-between gap-3 rounded-xl border px-4 py-3 ${TONE_CLASS[tone]}`}
    >
      <div className="flex min-w-0 items-start gap-3">
        <Icon size={18} className={`mt-0.5 shrink-0 ${TONE_ACCENT[tone]}`} />
        <div className="min-w-0">
          {title ? <p className={`text-sm font-semibold ${TONE_ACCENT[tone]}`}>{title}</p> : null}
          <div className={`text-sm text-muted ${title ? "mt-0.5" : ""}`}>{children}</div>
        </div>
      </div>
      {action}
    </div>
  );
}
