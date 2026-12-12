import type {
  ChatResponse,
  HealthResponse,
  IngestResponse,
  LawDetail,
  LawSummary,
} from "./types";

const API_BASE = "/api";

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      // ignore parse errors
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`);
  return handleJson<HealthResponse>(res);
}

export async function fetchLaws(category?: string, query?: string): Promise<LawSummary[]> {
  const params = new URLSearchParams();
  if (category && category !== "Сите") params.set("category", category);
  if (query && query.trim()) params.set("q", query.trim());
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/laws${qs ? `?${qs}` : ""}`);
  return handleJson<LawSummary[]>(res);
}

export async function fetchLawDetail(lawId: string): Promise<LawDetail> {
  const res = await fetch(`${API_BASE}/laws/${encodeURIComponent(lawId)}`);
  return handleJson<LawDetail>(res);
}

export async function sendChatQuestion(params: {
  question: string;
  history: { role: "user" | "assistant"; content: string }[];
  categoryFilter?: string;
}): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question: params.question,
      history: params.history,
      category_filter:
        params.categoryFilter && params.categoryFilter !== "Сите"
          ? params.categoryFilter
          : null,
    }),
  });
  return handleJson<ChatResponse>(res);
}

export async function reindexCorpus(): Promise<IngestResponse> {
  const res = await fetch(`${API_BASE}/ingest`, { method: "POST" });
  return handleJson<IngestResponse>(res);
}

export async function uploadLawFile(file: File): Promise<IngestResponse> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/upload`, {
    method: "POST",
    body: form,
  });
  return handleJson<IngestResponse>(res);
}
