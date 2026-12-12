import React from "react";
import { BookMarked, CheckCircle2, Info, Scale, Sparkles } from "lucide-react";
import type { ChatMessageItem, Citation } from "../types";

interface ChatMessageProps {
  message: ChatMessageItem;
  activeCitationId: string | null;
  onSelectCitation: (citation: Citation) => void;
  onSelectFollowUp: (question: string) => void;
  isLatestAssistant: boolean;
}

function renderInlineFormatting(
  text: string,
  citations: Citation[],
  activeCitationId: string | null,
  onSelectCitation: (citation: Citation) => void,
): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[\d+\])/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={idx} className="font-semibold text-zinc-950">
          {renderInlineFormatting(
            part.slice(2, -2),
            citations,
            activeCitationId,
            onSelectCitation,
          )}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={idx}
          className="rounded bg-zinc-100 px-1.5 py-0.5 text-xs font-medium text-sky-700 ring-1 ring-zinc-200"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    const citMatch = part.match(/^\[(\d+)\]$/);
    if (citMatch) {
      const num = Number(citMatch[1]);
      const found = citations.find((c) => c.index === num);
      if (found) {
        const isActive = activeCitationId === found.chunk_id;
        return (
          <button
            key={idx}
            type="button"
            onClick={() => onSelectCitation(found)}
            title={`${found.law_title} — ${found.article}`}
            className={`mx-0.5 inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-semibold align-baseline transition ${
              isActive
                ? "bg-zinc-950 text-sky-300 shadow-xs"
                : "bg-sky-50 text-sky-700 ring-1 ring-sky-200 hover:bg-zinc-950 hover:text-sky-300"
            }`}
          >
            <span>[{found.index}]</span>
            <span className="max-w-[140px] truncate">{found.article}</span>
          </button>
        );
      }
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function renderFormattedBody(
  content: string,
  citations: Citation[],
  activeCitationId: string | null,
  onSelectCitation: (citation: Citation) => void,
) {
  const lines = content.split("\n");
  const blocks: React.ReactNode[] = [];
  let bulletBuffer: string[] = [];

  const flushBullets = (keyPrefix: number) => {
    if (bulletBuffer.length === 0) return;
    blocks.push(
      <ul key={`ul-${keyPrefix}`} className="my-2 space-y-2 pl-1">
        {bulletBuffer.map((item, idx) => (
          <li
            key={idx}
            className="flex items-start gap-2.5 text-[15px] leading-relaxed text-zinc-800"
          >
            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-sky-500" />
            <span>
              {renderInlineFormatting(item, citations, activeCitationId, onSelectCitation)}
            </span>
          </li>
        ))}
      </ul>,
    );
    bulletBuffer = [];
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushBullets(idx);
      return;
    }
    if (line.startsWith("- ") || line.startsWith("• ") || line.startsWith("* ")) {
      bulletBuffer.push(line.slice(2).trim());
      return;
    }
    flushBullets(idx);

    if (line === "---" || line === "***") {
      blocks.push(<hr key={`hr-${idx}`} className="my-3 border-zinc-200" />);
      return;
    }

    const headingMatch = line.match(/^(#{1,3})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const headingText = headingMatch[2].trim();
      blocks.push(
        <h4
          key={`h-${idx}`}
          className={`mt-3 mb-1 font-bold text-zinc-950 ${
            level === 1 ? "text-base" : "text-[15px]"
          }`}
        >
          {renderInlineFormatting(headingText, citations, activeCitationId, onSelectCitation)}
        </h4>,
      );
      return;
    }

    if (line.startsWith("*") && line.endsWith("*") && !line.startsWith("**")) {
      blocks.push(
        <p key={`note-${idx}`} className="mt-3 border-t border-zinc-200 pt-2.5 text-xs italic text-zinc-500">
          {line.slice(1, -1)}
        </p>,
      );
      return;
    }

    blocks.push(
      <p key={`p-${idx}`} className="my-2 text-[15px] leading-relaxed text-zinc-800">
        {renderInlineFormatting(line, citations, activeCitationId, onSelectCitation)}
      </p>,
    );
  });

  flushBullets(lines.length);
  return blocks;
}

export function ChatMessage({
  message,
  activeCitationId,
  onSelectCitation,
  onSelectFollowUp,
  isLatestAssistant,
}: ChatMessageProps) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-2xl rounded-2xl rounded-tr-sm bg-zinc-950 px-4 py-3 text-[15px] leading-relaxed text-white shadow-xs">
          {message.content}
        </div>
      </div>
    );
  }

  const citations = message.citations || [];

  return (
    <div className="flex items-start gap-3">
      <div className="mt-1 hidden h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-zinc-950 text-sky-400 sm:flex">
        <Scale className="h-4 w-4" />
      </div>

      <div className="min-w-0 flex-1 space-y-3">
        <div className="rounded-2xl rounded-tl-sm border border-zinc-200 bg-white p-4 shadow-xs sm:p-5">
          {message.error ? (
            <p className="text-sm font-medium text-zinc-900">{message.error}</p>
          ) : (
            <div>
              {renderFormattedBody(
                message.content,
                citations,
                activeCitationId,
                onSelectCitation,
              )}
            </div>
          )}

          {message.grounding && (
            <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl bg-sky-50/70 px-3 py-2 text-xs text-zinc-700 ring-1 ring-sky-200">
              {message.grounding.mode === "llm_grounded" ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-sky-600" />
              ) : (
                <Info className="h-4 w-4 shrink-0 text-zinc-600" />
              )}
              <span>{message.grounding.note}</span>
            </div>
          )}
        </div>

        {citations.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-zinc-500">
              <BookMarked className="h-3.5 w-3.5 text-sky-500" />
              <span>Законски основи и членови (кликни за цел текст)</span>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {citations.map((cit) => {
                const isActive = activeCitationId === cit.chunk_id;
                return (
                  <button
                    key={cit.chunk_id}
                    type="button"
                    onClick={() => onSelectCitation(cit)}
                    className={`group flex flex-col items-start rounded-xl border p-3 text-left transition ${
                      isActive
                        ? "border-sky-500 bg-sky-50/60 shadow-xs"
                        : "border-zinc-200 bg-white hover:border-sky-300 hover:bg-sky-50/30"
                    }`}
                  >
                    <div className="flex w-full items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-bold text-zinc-950">
                        <span className="rounded bg-zinc-950 px-1.5 py-0.5 text-[11px] text-sky-300">
                          [{cit.index}]
                        </span>
                        <span>{cit.article}</span>
                      </span>
                      <span className="rounded-full bg-sky-50 px-2 py-0.5 text-[10px] font-semibold text-sky-700 ring-1 ring-sky-200">
                        {cit.source_type}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-1 text-xs font-semibold text-zinc-900">
                      {cit.law_title}
                    </p>
                    <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-zinc-500">
                      {cit.excerpt}
                    </p>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {isLatestAssistant && message.followUps && message.followUps.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <span className="inline-flex items-center gap-1 text-xs font-medium text-zinc-500">
              <Sparkles className="h-3.5 w-3.5 text-sky-500" />
              Следно прашање:
            </span>
            {message.followUps.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => onSelectFollowUp(q)}
                className="rounded-full border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 transition hover:border-sky-400 hover:bg-sky-50 hover:text-zinc-950"
              >
                {q}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
