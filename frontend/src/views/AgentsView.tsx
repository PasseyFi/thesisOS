import { useEffect, useState } from "react";
import { getAgents } from "../api";
import type { AgentCard } from "../types";

export function AgentsView() {
  const [agents, setAgents] = useState<AgentCard[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    getAgents()
      .then((rows) => {
        if (cancelled) return;
        setAgents(rows);
        setSelectedId((current) => current ?? rows[0]?.id ?? null);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load agents");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const selected = agents.find((agent) => agent.id === selectedId) ?? agents[0] ?? null;

  return (
    <div className="flex min-h-full">
      <aside className="w-56 shrink-0 border-r border-line px-3 py-5">
        <h2 className="px-2 text-2xl font-semibold tracking-tight">Agents</h2>
        <p className="mt-1 px-2 text-sm text-muted">Prompts and allowed tools. Read only.</p>
        <div className="mt-4 space-y-0.5">
          {loading ? <p className="px-2 text-sm text-muted">Loading agents…</p> : null}
          {agents.map((agent) => {
            const active = selected?.id === agent.id;
            return (
              <button
                key={agent.id}
                type="button"
                className={`flex w-full rounded-md px-2 py-1.5 text-left text-[13px] ${
                  active ? "bg-hover font-medium text-ink" : "text-muted hover:bg-hover"
                }`}
                onClick={() => setSelectedId(agent.id)}
              >
                {agent.name}
              </button>
            );
          })}
        </div>
      </aside>
      <div className="min-w-0 flex-1 px-6 py-5">
        {error ? <p className="text-sm text-crimson">{error}</p> : null}
        {selected ? (
          <>
            <h3 className="text-xl font-semibold tracking-tight">{selected.name}</h3>
            <p className="mt-1 text-sm leading-6 text-muted">{selected.role}</p>
            <section className="mt-5">
              <h4 className="text-sm font-medium">Allowed tools</h4>
              {selected.tools.length === 0 ? (
                <p className="mt-2 text-sm text-muted">This agent does not call tools.</p>
              ) : (
                <ul className="mt-2 space-y-2">
                  {selected.tools.map((tool) => (
                    <li key={tool.name} className="rounded-xl border border-line bg-surface p-3">
                      <p className="mono text-sm">{tool.name}</p>
                      <p className="mt-1 text-sm leading-6 text-muted">{tool.description}</p>
                      <p className="mt-1 text-xs text-muted">{tool.source}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className="mt-5">
              <h4 className="text-sm font-medium">Prompt</h4>
              <pre className="mt-2 overflow-x-auto whitespace-pre-wrap rounded-xl border border-line bg-paper p-4 font-mono text-xs leading-6 text-ink">
                {selected.prompt}
              </pre>
            </section>
          </>
        ) : !loading ? (
          <p className="text-sm text-muted">No agents are registered.</p>
        ) : null}
      </div>
    </div>
  );
}
