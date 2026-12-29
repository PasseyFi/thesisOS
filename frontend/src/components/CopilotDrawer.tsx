import { ChevronDown, ChevronRight, X } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { applyCopilotProposal, chatCopilot } from "../api";
import { AgentCallButton } from "./AgentCallButton";
import { requireHostedSignIn } from "../session";
import type {
  ChatMessage,
  CopilotChatResponse,
  CopilotContextType,
  CopilotProposal,
  CopilotToolTrace,
  Thesis,
} from "../types";
import { btnGhost, btnOutline, btnPrimary, btnSm, textarea } from "../ui";

interface CopilotDrawerProps {
  open: boolean;
  contextType: CopilotContextType;
  contextId: string | null;
  contextLabel: string;
  detached: boolean;
  onDetach: () => void;
  onClose: () => void;
  onApplied: (thesis: Thesis, kind: CopilotProposal["kind"]) => void;
}

interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  toolTrace?: CopilotToolTrace[];
  proposals?: CopilotProposal[];
}

const STARTERS: Record<CopilotContextType, string[]> = {
  portfolio: [
    "Where is my biggest hidden concentration risk?",
    "Which sleeve is driving portfolio vol versus target?",
    "Propose a hedge for the most crowded pair.",
  ],
  thesis: [
    "Screen peers by leverage/valuation and suggest a hedge leg",
    "What's the strongest bear case right now?",
    "Evaluate the driver formula against the hedge.",
  ],
  global: [
    "Screen neoclouds by debt and build a long/short credit-spread thesis",
    "Compare uranium miners by leverage and draft a pair",
    "Build a new thesis from a rates theme",
  ],
};

function renderInline(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={index} className="mono text-[12px]">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={index}>{part}</span>;
  });
}

function isTableLine(line: string): boolean {
  return line.trim().startsWith("|");
}

function isTableDivider(line: string): boolean {
  return /^\|?[\s:|-]+\|[\s:|-]*$/.test(line.trim());
}

function MarkdownTable({ lines }: { lines: string[] }) {
  const rows = lines
    .filter((line) => !isTableDivider(line))
    .map((line) =>
      line
        .split("|")
        .slice(1, line.trim().endsWith("|") ? -1 : undefined)
        .map((cell) => cell.trim()),
    );
  const [header, ...body] = rows;
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-xs">
        <thead>
          <tr>
            {(header ?? []).map((cell, index) => (
              <th key={`${cell}-${index}`} className="border-b border-line px-2 py-1 font-medium">
                {renderInline(cell)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((cell, cellIndex) => (
                <td key={`${rowIndex}-${cellIndex}`} className="mono border-b border-line px-2 py-1">
                  {renderInline(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MarkdownBody({ text }: { text: string }) {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const nodes: ReactNode[] = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }
    if (isTableLine(line)) {
      const table: string[] = [];
      while (index < lines.length && isTableLine(lines[index])) {
        table.push(lines[index]);
        index += 1;
      }
      nodes.push(<MarkdownTable key={`table-${index}`} lines={table} />);
      continue;
    }
    if (/^#{1,3}\s+/.test(line)) {
      nodes.push(
        <p key={`h-${index}`} className="font-medium">
          {renderInline(line.replace(/^#{1,3}\s+/, ""))}
        </p>,
      );
      index += 1;
      continue;
    }
    if (line.trim() === "---") {
      nodes.push(<hr key={`hr-${index}`} className="border-line" />);
      index += 1;
      continue;
    }
    if (line.trim().startsWith("- ")) {
      const items: string[] = [];
      while (index < lines.length && lines[index].trim().startsWith("- ")) {
        items.push(lines[index].trim().replace(/^- /, ""));
        index += 1;
      }
      nodes.push(
        <ul key={`ul-${index}`} className="list-disc space-y-1 pl-5">
          {items.map((item) => (
            <li key={item}>{renderInline(item)}</li>
          ))}
        </ul>,
      );
      continue;
    }
    const paragraph: string[] = [line];
    index += 1;
    while (
      index < lines.length &&
      lines[index].trim() &&
      !isTableLine(lines[index]) &&
      !/^#{1,3}\s+/.test(lines[index]) &&
      lines[index].trim() !== "---" &&
      !lines[index].trim().startsWith("- ")
    ) {
      paragraph.push(lines[index]);
      index += 1;
    }
    nodes.push(
      <p key={`p-${index}`} className="whitespace-pre-wrap">
        {renderInline(paragraph.join("\n"))}
      </p>,
    );
  }
  return <div className="space-y-2 text-sm leading-6">{nodes}</div>;
}

function ToolTrace({ traces }: { traces: CopilotToolTrace[] }) {
  const [open, setOpen] = useState(true);
  if (traces.length === 0) return null;
  return (
    <div className="mb-2 rounded-md border border-line bg-paper">
      <button
        type="button"
        className="flex w-full items-center gap-1 px-2 py-1.5 text-left text-xs text-muted"
        onClick={() => setOpen((value) => !value)}
      >
        {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        {traces.length} research step{traces.length === 1 ? "" : "s"}
      </button>
      {open ? (
        <ol className="space-y-1 border-t border-line px-2 py-2">
          {traces.map((trace) => (
            <li key={`${trace.step}-${trace.tool}`} className="text-xs">
              <span className="mono text-ink">
                {trace.step}. {trace.tool}
              </span>
              {trace.args_summary ? <span className="text-muted"> · {trace.args_summary}</span> : null}
              <p className="text-muted">{trace.result_summary}</p>
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}

export function CopilotDrawer({
  open,
  contextType,
  contextId,
  contextLabel,
  detached,
  onDetach,
  onClose,
  onApplied,
}: CopilotDrawerProps) {
  const [draft, setDraft] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [applying, setApplying] = useState<string | null>(null);
  const [applied, setApplied] = useState<Record<string, string>>({});

  const effectiveType: CopilotContextType = detached ? "global" : contextType;
  const starters = useMemo(() => STARTERS[effectiveType], [effectiveType]);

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
      const response: CopilotChatResponse = await chatCopilot({
        message: cleaned,
        history,
        context_type: effectiveType,
        context_id: detached ? null : contextId,
      });
      setTurns((current) => [
        ...current,
        {
          role: "assistant",
          content: response.reply,
          toolTrace: response.tool_trace,
          proposals: response.proposals,
        },
      ]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Copilot failed");
    } finally {
      setBusy(false);
    }
  }

  async function apply(proposal: CopilotProposal) {
    if (!requireHostedSignIn()) return;
    setApplying(proposal.id);
    setError(null);
    try {
      const result = await applyCopilotProposal({ proposal });
      setApplied((current) => ({ ...current, [proposal.id]: result.thesis.slug }));
      onApplied(result.thesis, proposal.kind);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not apply proposal");
    } finally {
      setApplying(null);
    }
  }

  return (
    <aside className="m-2 ml-0 flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-xl bg-surface shadow-card">
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-line px-4">
        <p className="text-sm font-medium">Copilot</p>
        <button
          type="button"
          className={`${btnGhost} ${btnSm} px-2`}
          aria-label="Close"
          onClick={onClose}
        >
          <X size={14} />
        </button>
      </header>
      <div className="flex items-center gap-2 border-b border-line px-4 py-2">
        <span className="inline-flex items-center gap-1 rounded-md bg-hover px-2 py-1 text-xs">
          {detached ? "Global Research" : contextLabel}
          {!detached && contextType !== "global" ? (
            <button type="button" aria-label="Detach context" className="text-muted hover:text-ink" onClick={onDetach}>
              <X size={12} />
            </button>
          ) : null}
        </span>
      </div>
      <div className="flex flex-wrap gap-2 border-b border-line px-4 py-3">
        {starters.map((chip) => (
          <button
            key={chip}
            type="button"
            className={`${btnOutline} ${btnSm} h-auto py-1 text-left text-muted`}
            disabled={busy}
            onClick={() => void send(chip)}
          >
            {chip}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-3">
        {turns.length === 0 ? (
          <p className="text-sm text-muted">Ask Copilot to screen peers, build a pair, or inspect the current book.</p>
        ) : null}
        {turns.map((turn, index) => (
          <div key={`${turn.role}-${index}`} className={turn.role === "user" ? "text-right" : ""}>
            {turn.role === "assistant" && turn.toolTrace ? <ToolTrace traces={turn.toolTrace} /> : null}
            <div
              className={`inline-block max-w-[95%] rounded-md border border-line px-3 py-2 text-left ${
                turn.role === "user" ? "bg-hover" : "bg-paper"
              }`}
            >
              {turn.role === "assistant" ? <MarkdownBody text={turn.content} /> : <p className="text-sm">{turn.content}</p>}
            </div>
            {turn.proposals && turn.proposals.length > 0 ? (
              <div className="mt-2 space-y-2">
                {turn.proposals.map((proposal) => (
                  <div key={proposal.id} className="rounded-md border border-line bg-surface p-3 text-left">
                    <p className="text-sm font-medium">{proposal.title}</p>
                    <p className="mt-1 text-xs text-muted">{proposal.summary}</p>
                    {applied[proposal.id] ? (
                      <p className="mt-2 text-xs text-forest">Applied to {applied[proposal.id]}</p>
                    ) : (
                      <button
                        type="button"
                        className={`mt-2 ${btnPrimary} ${btnSm}`}
                        disabled={applying === proposal.id}
                        onClick={() => void apply(proposal)}
                      >
                        {applying === proposal.id
                          ? "Applying…"
                          : proposal.kind === "create_thesis"
                            ? "Create Thesis"
                            : proposal.kind === "update_thesis"
                              ? "Update Thesis"
                              : "Save note"}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        ))}
        {busy ? <p className="text-xs text-muted">Running the research loop…</p> : null}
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
          className={`h-20 ${textarea}`}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Screen peers, compare leverage, or ask about the book"
        />
        <AgentCallButton
          type="submit"
          hint="Use the Copilot agent to answer."
          className={`mt-2 ${btnPrimary}`}
          disabled={busy || !draft.trim()}
        >
          Send
        </AgentCallButton>
      </form>
    </aside>
  );
}
