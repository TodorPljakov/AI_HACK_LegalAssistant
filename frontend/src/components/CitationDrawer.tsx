import { BookOpen, CheckCircle2, FileText, X } from "lucide-react";
import type { Citation } from "../types";

interface CitationDrawerProps {
  citation: Citation | null;
  onClose: () => void;
  onOpenLaw: (lawId: string) => void;
}

export function CitationDrawer({ citation, onClose, onOpenLaw }: CitationDrawerProps) {
  if (!citation) return null;

  return (
    <aside className="fixed inset-y-0 right-0 z-40 flex w-full max-w-md flex-col border-l border-zinc-200 bg-white shadow-2xl lg:static lg:z-0 lg:w-96 lg:shrink-0 lg:rounded-2xl lg:border lg:shadow-xs">
      <div className="flex items-start justify-between gap-3 border-b border-zinc-200 bg-zinc-50 px-4 py-3.5 lg:rounded-t-2xl">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="rounded-md bg-zinc-950 px-2 py-0.5 text-xs font-bold text-sky-300">
              Цитат [{citation.index}]
            </span>
            <span className="rounded-full bg-sky-50 px-2.5 py-0.5 text-[11px] font-semibold text-sky-700 ring-1 ring-sky-200">
              {citation.source_type}
            </span>
          </div>
          <h3 className="mt-2 text-sm font-bold leading-snug text-zinc-950">
            {citation.law_title}
          </h3>
          <p className="mt-0.5 text-xs font-semibold text-sky-700">
            {citation.article}
            {citation.article_title ? ` — ${citation.article_title}` : ""}
          </p>
        </div>

        <button
          type="button"
          onClick={onClose}
          className="rounded-lg p-1.5 text-zinc-500 transition hover:bg-white hover:text-zinc-950"
          aria-label="Затвори преглед на член"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-sky-50 px-3 py-2 text-xs text-zinc-800 ring-1 ring-sky-200">
          <span className="inline-flex items-center gap-1.5 font-medium">
            <CheckCircle2 className="h-4 w-4 text-sky-600" />
            Верификуван извор од корпусот
          </span>
          <span className="font-semibold text-sky-800">
            Релевантност: {Math.round(citation.score * 100)}%
          </span>
        </div>

        {citation.section && (
          <div className="text-xs font-medium text-zinc-500">
            Секција: <span className="text-zinc-950">{citation.section}</span>
          </div>
        )}

        <div>
          <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-zinc-500">
            Оригинален текст на членот
          </div>
          <div className="whitespace-pre-line rounded-xl border border-zinc-200 bg-zinc-50 p-3.5 text-sm leading-relaxed text-zinc-900">
            {citation.full_text}
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs text-zinc-500">
          <FileText className="h-3.5 w-3.5 shrink-0" />
          <span className="truncate">Датотека: {citation.source_file}</span>
        </div>
      </div>

      <div className="border-t border-zinc-200 p-3.5">
        <button
          type="button"
          onClick={() => onOpenLaw(citation.law_id)}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-zinc-950 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-zinc-800"
        >
          <BookOpen className="h-4 w-4 text-sky-400" />
          <span>Отвори го целиот пропис</span>
        </button>
      </div>
    </aside>
  );
}
