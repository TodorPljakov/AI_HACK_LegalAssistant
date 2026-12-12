import { useState } from "react";
import { CheckCircle2, Cpu, Database, RefreshCw, X } from "lucide-react";
import { reindexCorpus } from "../api";
import type { HealthResponse } from "../types";

interface SettingsModalProps {
  open: boolean;
  health: HealthResponse | null;
  onClose: () => void;
  onCorpusUpdated: () => void;
}

export function SettingsModal({
  open,
  health,
  onClose,
  onCorpusUpdated,
}: SettingsModalProps) {
  const [refreshing, setRefreshing] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  if (!open) return null;

  async function handleReindex() {
    setRefreshing(true);
    setStatusMsg(null);
    try {
      const res = await reindexCorpus();
      setStatusMsg(res.message);
      onCorpusUpdated();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Грешка при индексирање.");
    } finally {
      setRefreshing(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-zinc-200 bg-zinc-50 px-5 py-4">
          <h2 className="text-base font-bold text-zinc-950">
            Статус на системот и VEZILKA конфигурација
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-zinc-500 hover:bg-white hover:text-zinc-950"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4 p-5 text-sm">
          <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-4">
            <div className="flex items-center gap-2 font-semibold text-zinc-950">
              <Cpu className="h-4 w-4 text-sky-600" />
              <span>LLM и Ембединг поврзување</span>
            </div>
            <div className="mt-2.5 space-y-1.5 text-xs text-zinc-600">
              <p>
                <strong className="text-zinc-900">Режим:</strong>{" "}
                {health?.llm_configured ? (
                  <span className="font-semibold text-sky-700">
                    Поврзан со VEZILKA LLM ({health.llm_model})
                  </span>
                ) : (
                  <span className="font-semibold text-zinc-800">
                    Локален режим (директни законски извадоци — без API клуч)
                  </span>
                )}
              </p>
              <p>
                <strong className="text-zinc-900">LLM Endpoint:</strong>{" "}
                <code className="rounded bg-white px-1.5 py-0.5 text-[11px] ring-1 ring-zinc-200">
                  {health?.llm_base_url || "—"}
                </code>
              </p>
              <p>
                <strong className="text-zinc-900">Пребарување (Retrieval):</strong>{" "}
                <code className="rounded bg-white px-1.5 py-0.5 text-[11px] ring-1 ring-zinc-200">
                  Hybrid BM25 + {health?.embedding_mode || "local-char-tfidf"}
                </code>
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-4">
            <div className="flex items-center gap-2 font-semibold text-zinc-950">
              <Database className="h-4 w-4 text-sky-600" />
              <span>Правен корпус</span>
            </div>
            <p className="mt-2 text-xs text-zinc-600">
              Моментално се индексирани <strong className="text-zinc-950">{health?.indexed_laws ?? 0}</strong> прописи со{" "}
              <strong className="text-zinc-950">{health?.indexed_chunks ?? 0}</strong> членови/одредби. За да го додадете
              целиот <strong className="text-zinc-950">VEZILKA Legal Corpus</strong>, копирајте ги датотеките во папката{" "}
              <code className="rounded bg-white px-1.5 py-0.5 text-[11px] ring-1 ring-zinc-200">
                data/legal_corpus/
              </code>{" "}
              и кликнете „Освежи индекс“.
            </p>
          </div>

          {!health?.llm_configured && (
            <div className="rounded-xl border border-sky-200 bg-sky-50 p-3.5 text-xs leading-relaxed text-zinc-800">
              За целосно конверзациско објаснување со VEZILKA македонски LLM, копирајте{" "}
              <code>.env.example</code> во <code>.env</code>, внесете ги{" "}
              <code>OPENAI_BASE_URL</code>, <code>OPENAI_API_KEY</code> и{" "}
              <code>LLM_MODEL</code> од организаторите на хакатонот, па рестартирајте го backend-от.
            </div>
          )}

          {statusMsg && (
            <div className="flex items-center gap-2 rounded-xl bg-sky-50 px-3 py-2 text-xs font-medium text-sky-900 ring-1 ring-sky-200">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-sky-600" />
              <span>{statusMsg}</span>
            </div>
          )}

          <div className="flex justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={handleReindex}
              disabled={refreshing}
              className="inline-flex items-center gap-2 rounded-xl bg-zinc-950 px-4 py-2 text-xs font-semibold text-white transition hover:bg-zinc-800 disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 text-sky-400 ${refreshing ? "animate-spin" : ""}`} />
              <span>{refreshing ? "Се индексира..." : "Освежи индекс"}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
