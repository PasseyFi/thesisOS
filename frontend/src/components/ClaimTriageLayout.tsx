import type { ReactNode } from "react";

export interface ClaimTriageItem {
  id: string;
  title: string;
  subtitle?: string;
}

interface ClaimTriageLayoutProps {
  items: ClaimTriageItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  emptyLabel: string;
  children: ReactNode;
}

export function ClaimTriageLayout({
  items,
  selectedId,
  onSelect,
  emptyLabel,
  children,
}: ClaimTriageLayoutProps) {
  if (items.length === 0) {
    return <p className="text-sm text-muted">{emptyLabel}</p>;
  }

  return (
    <div className="grid gap-4 md:grid-cols-[minmax(12rem,16rem)_minmax(0,1fr)]">
      <nav
        className="max-h-[70vh] overflow-y-auto rounded-xl border border-line bg-surface"
        aria-label="Thesis titles"
      >
        <ul>
          {items.map((item) => {
            const active = item.id === selectedId;
            return (
              <li key={item.id} className="border-b border-line last:border-b-0">
                <button
                  type="button"
                  className={`w-full px-3 py-2.5 text-left ${
                    active ? "bg-hover text-ink" : "text-muted hover:bg-hover hover:text-ink"
                  }`}
                  aria-current={active ? "true" : undefined}
                  onClick={() => onSelect(item.id)}
                >
                  <span className="block text-sm font-medium leading-5">{item.title}</span>
                  {item.subtitle ? (
                    <span className="mt-0.5 block truncate text-xs text-muted">{item.subtitle}</span>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="min-w-0">{children}</div>
    </div>
  );
}
