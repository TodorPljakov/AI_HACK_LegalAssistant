export interface Citation {
  index: number;
  chunk_id: string;
  law_id: string;
  law_title: string;
  category: string;
  source_type: string;
  article: string;
  article_title: string;
  section: string;
  excerpt: string;
  full_text: string;
  source_file: string;
  score: number;
  cited_in_answer: boolean;
}

export interface GroundingReport {
  total_citations_used: number;
  verified_citations: number;
  mode: "llm_grounded" | "extractive_fallback";
  note: string;
}

export interface ChatResponse {
  answer: string;
  plain_summary: string;
  citations: Citation[];
  grounding: GroundingReport;
  follow_up_questions: string[];
}

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  grounding?: GroundingReport;
  followUps?: string[];
  error?: string;
}

export interface LawSummary {
  law_id: string;
  law_title: string;
  category: string;
  source_type: string;
  article_count: number;
  source_file: string;
  is_sample: boolean;
}

export interface LawArticleItem {
  chunk_id: string;
  article: string;
  article_title: string;
  section: string;
  text: string;
}

export interface LawDetail extends LawSummary {
  articles: LawArticleItem[];
}

export interface HealthResponse {
  status: string;
  app_title: string;
  llm_configured: boolean;
  llm_model: string;
  llm_base_url: string;
  embedding_mode: string;
  indexed_laws: number;
  indexed_chunks: number;
  categories: string[];
}

export interface IngestResponse {
  indexed_laws: number;
  indexed_chunks: number;
  files_processed: number;
  message: string;
}
