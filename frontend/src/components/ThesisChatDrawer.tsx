import { X } from "lucide-react";
import { useState } from "react";
import { chatThesis, saveChatInsight } from "../api";
import { requireHostedSignIn } from "../session";
import type { ChatMessage, ChatToolCall, Thesis } from "../types";
import { btnGhost, btnSm } from "../ui";
import { ChatAssistantBlock, ChatComposer, ChatEmpty, ChatSuggestions, ChatUserBubble } from "./ChatComposer";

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

  const empty = turns.length === 0;

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/40">
      <button type="button" className="h-full flex-1 cursor-default" aria-label="Close interrogation" onClick={onClose} />
      <aside className="flex h-full w-full max-w-md flex-col border-l border-line bg-surface">
        <header className="flex items-start justify-between px-4 py-3">
          <div>
            <p className="text-[11px] uppercase tracking-[0.16em] text-muted">Interrogate</p>
            <h2 className="text-xl font-semibold tracking-tight">{thesis.title}</h2>
          </div>
          <button type="button" className={`${btnGhost} ${btnSm} px-2`} aria-label="Close" onClick={onClose}>
            <X size={14} />
          </button>
        </header>
        {empty ? (
          <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-6 px-4 py-6">
            <ChatEmpty title="How can I help with this thesis?" lead="Ask about a ticker, a hedge, or the strongest bear case." />
            <div className="w-full">
              <ChatComposer
                value={draft}
                onChange={setDraft}
                onSubmit={() => void send(draft)}
                placeholder="Compare TLT vs IEF duration"
                hint="Use the Interrogation agent to answer."
                busy={busy}
              />
            </div>
            <ChatSuggestions items={STARTERS} disabled={busy} onPick={(chip) => void send(chip)} />
            {error ? <p className="text-sm text-crimson">{error}</p> : null}
          </div>
        ) : (
          <>
            <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-3">
              {turns.map((turn, index) => (
                <div key={`${turn.role}-${index}`}>
                  {turn.role === "user" ? (
                    <ChatUserBubble text={turn.content} />
                  ) : (
                    <ChatAssistantBlock>
                      {turn.toolCalls && turn.toolCalls.length > 0 ? (
                        <div className="mb-2 flex flex-wrap gap-1">
                          {turn.toolCalls.map((call, callIndex) => (
                            <span
                              key={`${call.tool}-${callIndex}`}
                              className="mono rounded-full border border-line bg-paper px-2 py-0.5 text-[10px] text-muted"
                              title={call.summary}
                            >
                              {call.tool}
                              {call.query_or_args ? `("${call.query_or_args}")` : ""}
                            </span>
                          ))}
                        </div>
                      ) : null}
                      <p className="whitespace-pre-wrap">{turn.content}</p>
                      <button
                        type="button"
                        className="mt-2 text-xs text-muted hover:text-ink"
                        disabled={saving === turn.content}
                        onClick={() => void saveInsight(turn.content)}
                      >
                        {saving === turn.content ? "Saving…" : "Save insight to sources"}
                      </button>
                    </ChatAssistantBlock>
                  )}
                </div>
              ))}
              {busy ? <p className="text-xs text-muted">Running tools and drafting a reply…</p> : null}
              {error ? <p className="text-sm text-crimson">{error}</p> : null}
            </div>
            <div className="px-4 pb-4">
              <ChatComposer
                value={draft}
                onChange={setDraft}
                onSubmit={() => void send(draft)}
                placeholder="Compare TLT vs IEF duration"
                hint="Use the Interrogation agent to answer."
                busy={busy}
              />
            </div>
          </>
        )}
      </aside>
    </div>
  );
}
