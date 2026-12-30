import { ArrowUp } from "lucide-react";
import { useEffect, useRef, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { AgentCallButton } from "./AgentCallButton";

interface ChatComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  placeholder: string;
  hint: string;
  disabled?: boolean;
  busy?: boolean;
}

export function ChatComposer({
  value,
  onChange,
  onSubmit,
  placeholder,
  hint,
  disabled = false,
  busy = false,
}: ChatComposerProps) {
  const areaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    const area = areaRef.current;
    if (!area) return;
    area.style.height = "auto";
    area.style.height = `${Math.min(area.scrollHeight, 160)}px`;
  }, [value]);

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (disabled || busy || !value.trim()) return;
    onSubmit();
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form className="chat-composer rounded-2xl border border-line bg-surface p-3 shadow-xs" onSubmit={submit}>
      <textarea
        ref={areaRef}
        rows={1}
        value={value}
        disabled={disabled}
        placeholder={placeholder}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
      />
      <div className="mt-2 flex items-center justify-between gap-2">
        <p className="text-[11px] text-muted">Enter to send · Shift+Enter for a new line</p>
        <AgentCallButton
          compact
          type="submit"
          hint={hint}
          aria-label="Send message"
          disabled={disabled || busy || !value.trim()}
          className="inline-flex size-9 items-center justify-center rounded-full bg-slate text-paper disabled:opacity-40"
        >
          <ArrowUp size={16} />
        </AgentCallButton>
      </div>
    </form>
  );
}

export function ChatSuggestions({
  items,
  disabled,
  onPick,
}: {
  items: string[];
  disabled?: boolean;
  onPick: (item: string) => void;
}) {
  if (items.length === 0) return null;
  return (
    <div className="flex flex-wrap justify-center gap-2">
      {items.map((item) => (
        <button
          key={item}
          type="button"
          disabled={disabled}
          className="rounded-full border border-line bg-surface px-3 py-1.5 text-left text-xs text-muted hover:bg-hover hover:text-ink disabled:opacity-50"
          onClick={() => onPick(item)}
        >
          {item}
        </button>
      ))}
    </div>
  );
}

export function ChatEmpty({ title, lead }: { title: string; lead: string }) {
  return (
    <div className="mx-auto max-w-lg px-4 text-center">
      <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
      <p className="mt-2 text-sm text-muted">{lead}</p>
    </div>
  );
}

export function ChatUserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] rounded-2xl bg-hover px-3.5 py-2 text-sm leading-6">{text}</p>
    </div>
  );
}

export function ChatAssistantBlock({ children }: { children: ReactNode }) {
  return <div className="max-w-[92%] text-sm leading-6">{children}</div>;
}
