import { useEffect, useRef, useState } from "react";
import { chatWorkspace, getWorkspace } from "../api";
import { AgentCallButton } from "../components/AgentCallButton";
import { requireHostedSignIn } from "../session";
import type { ChatMessage } from "../types";
import { btnPrimary, textarea } from "../ui";

interface WorkspaceChatViewProps {
  slug: string;
}

export function WorkspaceChatView({ slug }: WorkspaceChatViewProps) {
  const [title, setTitle] = useState(slug);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setDraft("");
    getWorkspace(slug)
      .then((detail) => {
        if (cancelled) return;
        setTitle(detail.workspace.title);
        setMessages(detail.messages);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load workspace");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [slug]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages, busy]);

  async function send() {
    if (!requireHostedSignIn()) return;
    const cleaned = draft.trim();
    if (!cleaned || busy) return;
    setDraft("");
    setBusy(true);
    setError(null);
    setMessages((current) => [...current, { role: "user", content: cleaned }]);
    try {
      const response = await chatWorkspace(slug, { message: cleaned });
      setMessages(response.messages);
    } catch (err: unknown) {
      setMessages((current) => current.slice(0, -1));
      setDraft(cleaned);
      setError(err instanceof Error ? err.message : "Chat failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="border-b border-line px-6 py-4">
        <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
        <p className="mt-1 text-sm text-muted">
          Saved chat thread. This is separate from the copilot agent. Messages stay with this thread.
        </p>
      </div>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-6 py-4">
        {loading ? <p className="text-sm text-muted">Loading workspace…</p> : null}
        {!loading && messages.length === 0 ? (
          <p className="text-sm text-muted">Ask a question or leave a note in this workspace.</p>
        ) : null}
        {messages.map((message, index) => (
          <div key={`${message.role}-${index}`} className={message.role === "user" ? "text-right" : ""}>
            <p
              className={`inline-block max-w-[85%] rounded-xl px-3 py-2 text-sm leading-6 ring-1 ring-ink/10 ${
                message.role === "user" ? "bg-hover" : "bg-paper"
              }`}
            >
              {message.content}
            </p>
          </div>
        ))}
        {busy ? <p className="text-xs text-muted">Drafting a reply…</p> : null}
        {error ? <p className="text-sm text-crimson">{error}</p> : null}
        <div ref={bottomRef} />
      </div>
      <form
        className="border-t border-line px-6 py-4"
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <textarea
          className={`h-20 ${textarea}`}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Write a message"
          disabled={loading}
        />
        <div className="mt-2 flex justify-end">
          <AgentCallButton
            type="submit"
            hint="Use the Chat thread agent to reply here."
            className={btnPrimary}
            disabled={busy || loading || !draft.trim()}
          >
            Send
          </AgentCallButton>
        </div>
      </form>
    </div>
  );
}
