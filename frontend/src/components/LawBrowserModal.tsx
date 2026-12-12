import { useEffect, useState } from "react";
import { ArrowLeft, BookOpen, FileUp, Loader2, Search, X } from "lucide-react";
import { fetchLawDetail, fetchLaws, uploadLawFile } from "../api";
import type { LawDetail, LawSummary } from "../types";

interface LawBrowserModalProps {
  open: boolean;
  initialLawId: string | null;
  onClose: () => void;
  onCorpusUpdated: () => void;
}

export function LawBrowserModal({
  open,
  initialLawId,
  onClose,
  onCorpusUpdated,
}: LawBrowserModalProps) {
  const [laws, setLaws] = useState<LawSummary[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(false);
  const [selectedLaw, setSelectedLaw] = useState<LawDetail | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    fetchLaws(undefined, search)
      .then(setLaws)
      .finally(() => setLoading(false));
  }, [open, search]);

  useEffect(() => {
    if (!open || !initialLawId) {
      setSelectedLaw(null);
      return;
    }
    setLoading(true);
    fetchLawDetail(initialLawId)
      .then(setSelectedLaw)
      .finally(() => setLoading(false));
  }, [open, initialLawId]);

  if (!open) return null;

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadMsg(null);
    try {
      const res = await uploadLawFile(file);
      setUploadMsg(res.message);
      const refreshed = await fetchLaws(undefined, search);
      setLaws(refreshed);
      onCorpusUpdated();
    } catch (err) {
      setUploadMsg(err instanceof Error ? err.message : "Грешка при прикачување.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-3 backdrop-blur-xs sm:p-6">
      <div className="flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between gap-3 border-b border-zinc-200 bg-zinc-50 px-5 py-4">
          <div className="flex items-center gap-2.5">
            {selectedLaw ? (
              <button
                type="button"
                onClick={() => setSelectedLaw(null)}
                className="rounded-lg border border-zinc-200 bg-white p-1.5 text-zinc-900 hover:border-sky-400"
              >
                <ArrowLeft className="h-4 w-4" />
              </button>
            ) : (
              <BookOpen className="h-5 w-5 text-sky-600" />
            )}
            <div>
              <h2 className="text-base font-bold text-zinc-950">
                {selectedLaw ? selectedLaw.law_title : "Правен корпус — Вчитани закони и прописи"}
              </h2>
              <p className="text-xs text-zinc-500">
                {selectedLaw
                  ? `${selectedLaw.article_count} индексирани одредби · ${selectedLaw.source_file}`
                  : "Прелистајте ги достапните закони или додадете датотеки од VEZILKA Legal Corpus"}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-zinc-500 hover:bg-white hover:text-zinc-950"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {!selectedLaw && (
          <div className="flex flex-col gap-3 border-b border-zinc-200 bg-white px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Пребарај закон по наслов или област..."
                className="w-full rounded-xl border border-zinc-200 bg-zinc-50 py-2 pl-9 pr-3 text-sm text-zinc-950 outline-none focus:border-sky-400 focus:bg-white"
              />
            </div>

            <label className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-xl bg-zinc-950 px-4 py-2 text-xs font-semibold text-white transition hover:bg-zinc-800">
              {uploading ? (
                <Loader2 className="h-4 w-4 animate-spin text-sky-400" />
              ) : (
                <FileUp className="h-4 w-4 text-sky-400" />
              )}
              <span>{uploading ? "Се вчитува..." : "Додај закон (JSON/MD/PDF)"}</span>
              <input
                type="file"
                accept=".json,.jsonl,.md,.txt,.csv,.pdf"
                onChange={handleFileChange}
                className="hidden"
              />
            </label>
          </div>
        )}

        {uploadMsg && (
          <div className="border-b border-sky-200 bg-sky-50 px-5 py-2 text-xs font-medium text-sky-900">
            {uploadMsg}
          </div>
        )}

        <div className="flex-1 overflow-y-auto p-5">
          {loading ? (
            <div className="flex items-center justify-center py-12 text-sm text-zinc-500">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-sky-500" />
              Се вчитува...
            </div>
          ) : selectedLaw ? (
            <div className="space-y-4">
              {selectedLaw.articles.map((art) => (
                <div
                  key={art.chunk_id}
                  className="rounded-xl border border-zinc-200 bg-zinc-50 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-bold text-sky-700">
                      {art.article}
                      {art.article_title ? ` — ${art.article_title}` : ""}
                    </span>
                    {art.section && (
                      <span className="text-xs text-zinc-500">{art.section}</span>
                    )}
                  </div>
                  <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-zinc-800">
                    {art.text}
                  </p>
                </div>
              ))}
            </div>
          ) : laws.length === 0 ? (
            <div className="py-12 text-center text-sm text-zinc-500">
              Нема пронајдени закони за ова пребарување.
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {laws.map((law) => (
                <button
                  key={law.law_id}
                  type="button"
                  onClick={() => {
                    setLoading(true);
                    fetchLawDetail(law.law_id)
                      .then(setSelectedLaw)
                      .finally(() => setLoading(false));
                  }}
                  className="flex flex-col items-start rounded-xl border border-zinc-200 bg-white p-4 text-left transition hover:border-sky-400 hover:bg-sky-50/40"
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <span className="rounded-full bg-sky-50 px-2.5 py-0.5 text-[11px] font-semibold text-sky-700 ring-1 ring-sky-200">
                      {law.category}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {law.is_sample && (
                        <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[10px] font-semibold text-zinc-700 ring-1 ring-zinc-200">
                          Извадок
                        </span>
                      )}
                      <span className="text-[11px] font-medium text-zinc-500">
                        {law.article_count} чл.
                      </span>
                    </div>
                  </div>
                  <h3 className="mt-2 text-sm font-bold text-zinc-950">
                    {law.law_title}
                  </h3>
                  <p className="mt-1 text-xs text-zinc-500">
                    {law.source_type} · {law.source_file}
                  </p>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
