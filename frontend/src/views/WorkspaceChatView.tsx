import { useEffect, useRef, useState } from "react";
import { chatWorkspace, getWorkspace } from "../api";
import { ChatAssistantBlock, ChatComposer, ChatEmpty, ChatUserBubble } from "../components/ChatComposer";
import { requireHostedSignIn } from "../session";
import type { ChatMessage } from "../types";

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

  const empty = !loading && messages.length === 0;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="px-6 py-4">
        <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
        <p className="mt-1 text-sm text-muted">Saved chat thread. Messages stay with this workspace.</p>
      </div>
      {empty ? (
        <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-6 px-6 pb-10">
          <ChatEmpty title="How can I help in this thread?" lead="Ask a question or leave a note. This chat stays separate from Copilot." />
          <div className="w-full max-w-2xl">
            <ChatComposer
              value={draft}
              onChange={setDraft}
              onSubmit={() => void send()}
              placeholder="Write a message"
              hint="Use the Chat thread agent to reply here."
              disabled={loading}
              busy={busy}
            />
          </div>
          {error ? <p className="text-sm text-crimson">{error}</p> : null}
        </div>
      ) : (
        <>
          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-2">
            {loading ? <p className="text-sm text-muted">Loading workspace…</p> : null}
            {messages.map((message, index) =>
              message.role === "user" ? (
                <ChatUserBubble key={`${message.role}-${index}`} text={message.content} />
              ) : (
                <ChatAssistantBlock key={`${message.role}-${index}`}>
                  <p className="whitespace-pre-wrap">{message.content}</p>
                </ChatAssistantBlock>
              ),
            )}
            {busy ? <p className="text-xs text-muted">Drafting a reply…</p> : null}
            {error ? <p className="text-sm text-crimson">{error}</p> : null}
            <div ref={bottomRef} />
          </div>
          <div className="px-6 pb-5">
            <div className="mx-auto w-full max-w-3xl">
              <ChatComposer
                value={draft}
                onChange={setDraft}
                onSubmit={() => void send()}
                placeholder="Write a message"
                hint="Use the Chat thread agent to reply here."
                disabled={loading}
                busy={busy}
              />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
