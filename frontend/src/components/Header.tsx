import { BookOpen, RotateCcw, Scale, Settings2 } from "lucide-react";
import type { HealthResponse } from "../types";

interface HeaderProps {
  health: HealthResponse | null;
  onOpenLaws: () => void;
  onOpenSettings: () => void;
  onNewChat: () => void;
  hasMessages: boolean;
}

export function Header({
  health,
  onOpenLaws,
  onOpenSettings,
  onNewChat,
  hasMessages,
}: HeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-zinc-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-zinc-950 text-sky-400 shadow-xs ring-1 ring-zinc-900">
            <Scale className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-extrabold tracking-tight text-zinc-950 sm:text-lg">
                Право на дофат
              </h1>
              <span className="hidden rounded-full bg-sky-50 px-2.5 py-0.5 text-[11px] font-semibold text-sky-700 ring-1 ring-sky-200 sm:inline-block">
                АЈ ХАК · VEZILKA
              </span>
            </div>
            <p className="text-xs text-zinc-500">
              Македонски AI правен водич за граѓани
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {health && (
            <button
              type="button"
              onClick={onOpenSettings}
              className="hidden items-center gap-1.5 rounded-full border border-zinc-200 bg-zinc-50 px-3 py-1.5 text-xs font-medium text-zinc-700 transition hover:border-sky-300 hover:bg-sky-50 hover:text-zinc-950 md:inline-flex"
              title="Статус на моделот и корпусот"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  health.llm_configured ? "bg-sky-500" : "bg-zinc-400"
                }`}
              />
              <span>
                {health.llm_configured ? "VEZILKA LLM" : "Локален извадок"}
              </span>
              <span className="text-zinc-400">·</span>
              <span>{health.indexed_chunks} члена</span>
            </button>
          )}

          <button
            type="button"
            onClick={onOpenLaws}
            className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-200 bg-white px-3 py-2 text-xs font-semibold text-zinc-900 transition hover:border-sky-400 hover:bg-sky-50 sm:text-sm"
          >
            <BookOpen className="h-4 w-4 text-sky-600" />
            <span className="hidden sm:inline">Пребарај закони</span>
            <span className="sm:hidden">Закони</span>
          </button>

          <button
            type="button"
            onClick={onOpenSettings}
            className="inline-flex items-center justify-center rounded-xl border border-zinc-200 bg-white p-2 text-zinc-600 transition hover:border-sky-400 hover:bg-sky-50 hover:text-zinc-950"
            title="Поставки и правен корпус"
            aria-label="Поставки и правен корпус"
          >
            <Settings2 className="h-4 w-4" />
          </button>

          {hasMessages && (
            <button
              type="button"
              onClick={onNewChat}
              className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-950 px-3 py-2 text-xs font-semibold text-white transition hover:bg-zinc-800 sm:text-sm"
            >
              <RotateCcw className="h-3.5 w-3.5 text-sky-400" />
              <span className="hidden sm:inline">Нов разговор</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
