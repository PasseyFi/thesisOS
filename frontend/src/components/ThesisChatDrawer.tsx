import { useState } from "react";
import { chatThesis, saveChatInsight } from "../api";
import { requireHostedSignIn } from "../session";
import type { ChatMessage, ChatToolCall, Thesis } from "../types";

interface ThesisChatDrawerProps {
  thesis: Thesis;
  open: boolean;
  onClose: () => void;
  onInsightSaved: () => void;
}

interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  toolCalls?: ChatToolCall[];
}

const STARTERS = [
  "Explain each ticker & hedge leg",
  "What's the strongest bear case right now?",
  "Stress-test liquidity & crowding risk",
];

export function ThesisChatDrawer({ thesis, open, onClose, onInsightSaved }: ThesisChatDrawerProps) {
  const [draft, setDraft] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState<string | null>(null);

  if (!open) return null;

  async function send(message: string) {
    if (!requireHostedSignIn()) return;
    const cleaned = message.trim();
    if (!cleaned || busy) return;
    const history: ChatMessage[] = turns.map((turn) => ({ role: turn.role, content: turn.content }));
    setTurns((current) => [...current, { role: "user", content: cleaned }]);
    setDraft("");
    setBusy(true);
    setError(null);
    try {
      const response = await chatThesis(thesis.slug, { message: cleaned, history });
      setTurns((current) => [
        ...current,
        { role: "assistant", content: response.reply, toolCalls: response.tool_calls },
      ]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Interrogation failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveInsight(summary: string) {
    setSaving(summary);
    setError(null);
    try {
      await saveChatInsight(thesis.slug, { summary });
      onInsightSaved();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save insight");
    } finally {
      setSaving(null);
    }
  }

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/40">
      <button type="button" className="h-full flex-1 cursor-default" aria-label="Close interrogation" onClick={onClose} />
      <aside className="flex h-full w-full max-w-md flex-col border-l border-line bg-surface">
        <header className="flex items-start justify-between border-b border-line px-4 py-3">
          <div>
            <p className="text-[11px] uppercase tracking-[0.16em] text-muted">Interrogate</p>
            <h2 className="serif text-2xl">{thesis.title}</h2>
          </div>
          <button type="button" className="border border-line px-2 py-1 text-xs" onClick={onClose}>
            Close
          </button>
        </header>
        <div className="flex flex-wrap gap-2 border-b border-line px-4 py-3">
          {STARTERS.map((chip) => (
            <button
              key={chip}
              type="button"
              className="border border-line px-2 py-1 text-left text-xs text-muted hover:bg-hover"
              disabled={busy}
              onClick={() => void send(chip)}
            >
              {chip}
            </button>
          ))}
        </div>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-3">
          {turns.length === 0 ? (
            <p className="text-sm text-muted">Ask about this thesis, a ticker, or a hedge structure.</p>
          ) : null}
          {turns.map((turn, index) => (
            <div key={`${turn.role}-${index}`} className={turn.role === "user" ? "text-right" : ""}>
              {turn.toolCalls && turn.toolCalls.length > 0 ? (
                <div className="mb-1 flex flex-wrap gap-1">
                  {turn.toolCalls.map((call, callIndex) => (
                    <span
                      key={`${call.tool}-${callIndex}`}
                      className="mono border border-line bg-paper px-2 py-0.5 text-[10px] text-muted"
                      title={call.summary}
                    >
                      {call.tool}({call.query_or_args ? `"${call.query_or_args}"` : ""})
                    </span>
                  ))}
                </div>
              ) : null}
              <p className={`inline-block max-w-[95%] border border-line px-3 py-2 text-sm ${turn.role === "user" ? "bg-hover" : "bg-paper"}`}>
                {turn.content}
              </p>
              {turn.role === "assistant" ? (
                <div className="mt-1">
                  <button
                    type="button"
                    className="text-xs text-slate"
                    disabled={saving === turn.content}
                    onClick={() => void saveInsight(turn.content)}
                  >
                    {saving === turn.content ? "Saving…" : "Save Insight to Sources"}
                  </button>
                </div>
              ) : null}
            </div>
          ))}
          {busy ? <p className="text-xs text-muted">Running tools and drafting a reply…</p> : null}
          {error ? <p className="text-sm text-crimson">{error}</p> : null}
        </div>
        <form
          className="border-t border-line p-3"
          onSubmit={(event) => {
            event.preventDefault();
            void send(draft);
          }}
        >
          <textarea
            className="h-20 w-full border border-line bg-paper px-2 py-1 text-sm"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Compare TLT vs IEF duration"
          />
          <button
            type="submit"
            className="mt-2 border border-slate bg-slate px-3 py-1.5 text-sm text-paper disabled:opacity-50"
            disabled={busy || !draft.trim()}
          >
            Send
          </button>
        </form>
      </aside>
    </div>
  );
}
