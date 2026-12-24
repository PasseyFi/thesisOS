import { useEffect, useState } from "react";
import { getTheses } from "../api";
import type { Thesis } from "../types";

function exitTrigger(thesis: Thesis): string {
  const broken = thesis.observables.find(
    (item) => item.kind === "invalidation" && item.status === "broken",
  );
  if (broken) return broken.description;
  const invalidation = thesis.observables.find((item) => item.kind === "invalidation");
  return invalidation?.description ?? "No locked exit trigger";
}

export function ClosedLedgerView() {
  const [theses, setTheses] = useState<Thesis[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getTheses()
      .then((rows) =>
        setTheses(rows.filter((thesis) => ["validated", "invalidated", "closed"].includes(thesis.status))),
      )
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load closed ledger");
      });
  }, []);

  return (
    <div className="px-6 py-6">
      <h2 className="text-2xl font-semibold tracking-tight">Closed Ledger</h2>
      <p className="mt-1 text-sm text-muted">Validated, invalidated, and closed theses with the exit trigger and post-mortem.</p>
      {error ? <p className="mt-3 text-sm text-crimson">{error}</p> : null}
      <div className="mt-5 overflow-x-auto border border-line">
        <table className="w-full text-left text-sm">
          <thead className="bg-paper text-xs uppercase tracking-wide text-muted">
            <tr>
              <th className="px-3 py-2">Thesis</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">Exit trigger</th>
              <th className="px-3 py-2">Post-mortem</th>
              <th className="px-3 py-2">Updated</th>
            </tr>
          </thead>
          <tbody>
            {theses.map((thesis) => (
              <tr key={thesis.slug} className="border-t border-line bg-surface align-top">
                <td className="px-3 py-3">
                  <p className="serif text-lg">{thesis.title}</p>
                  <p className="text-xs text-muted">{thesis.market}</p>
                </td>
                <td className="mono px-3 py-3">{thesis.status}</td>
                <td className="px-3 py-3">{exitTrigger(thesis)}</td>
                <td className="px-3 py-3">{thesis.close_note ?? "—"}</td>
                <td className="mono px-3 py-3 text-xs text-muted">{thesis.updated_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {theses.length === 0 ? (
          <p className="bg-surface px-3 py-6 text-sm text-muted">No closed theses yet.</p>
        ) : null}
      </div>
    </div>
  );
}
