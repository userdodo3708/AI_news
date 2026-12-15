export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export type HealthResponse = { status: string; version: string };

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/healthz", { signal });
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = await resp.json();
      detail = typeof body?.detail === "string" ? body.detail : JSON.stringify(body?.detail ?? body);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export type SourceRef = { id: number; name?: string; credibility_tier?: number };

export type Article = {
  id: number;
  title: string;
  url: string;
  source: SourceRef;
  author?: string | null;
  published_at?: string | null;
  summary: string;
  summary_zh?: string | null;
  key_points: { point: string; evidence: string }[];
  category?: string | null;
  tags: string[];
  importance_score?: number | null;
  novelty_score?: number | null;
  credibility_score?: number | null;
  final_score?: number | null;
  status: string;
  duplicate_of?: number | null;
  event_id?: number | null;
  model_version?: string | null;
  prompt_version?: string | null;
  analyzed_at?: string | null;
  created_at?: string | null;
  entities?: { id: number; name: string; canonical_name: string; entity_type: string; role?: string | null }[];
  event?: { id: number; title: string; verification_status: string } | null;
  reports?: { report_id: number; title: string; status: string; ref_no: number }[];
  chunk_count?: number;
};

export type ArticleList = { items: Article[]; total: number; page: number; page_size: number };

export type SearchFilters = {
  category?: string;
  source_id?: number;
  min_score?: number;
  date_from?: string;
  date_to?: string;
};

export type SearchHit = {
  chunk_id: number;
  article_id: number;
  title: string;
  url: string;
  category?: string | null;
  final_score?: number | null;
  published_at?: string | null;
  source_name?: string;
  credibility_tier?: number;
  snippet: string;
  rrf_score: number;
  keyword_rank?: number | null;
  vector_rank?: number | null;
  vector_similarity?: number | null;
};

export type SearchResult = {
  query: string;
  results: SearchHit[];
  keyword_candidates: number;
  vector_candidates: number;
  vector_ok: boolean;
};

export type Citation = {
  ref_no: number;
  article_id: number;
  chunk_id?: number | null;
  title: string;
  url: string;
  source_name?: string;
  published_at?: string | null;
  snippet?: string;
};

export type QaResult = {
  run_id: number;
  answer: string;
  citations: Citation[];
  retrieved: number;
  vector_ok: boolean;
  model?: string | null;
};

export function listArticles(params: Record<string, string | number | undefined>): Promise<ArticleList> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "") qs.set(key, String(value));
  });
  return apiFetch<ArticleList>(`/api/v1/articles?${qs.toString()}`);
}

export function getArticle(id: number): Promise<Article> {
  return apiFetch<Article>(`/api/v1/articles/${id}`);
}

export function searchArticles(query: string, filters: SearchFilters = {}, topK = 8): Promise<SearchResult> {
  return apiFetch<SearchResult>("/api/v1/search", {
    method: "POST",
    body: JSON.stringify({ query, filters, top_k: topK }),
  });
}

export function askQuestion(question: string, filters: SearchFilters = {}, topK = 8): Promise<QaResult> {
  return apiFetch<QaResult>("/api/v1/qa", {
    method: "POST",
    body: JSON.stringify({ question, filters, top_k: topK, stream: false }),
  });
}

export type ReportSummary = {
  id: number;
  report_type: string;
  title: string;
  period_start?: string | null;
  period_end?: string | null;
  status: string;
  citation_count?: number;
  published_at?: string | null;
  created_at?: string | null;
};

export type ReportDetail = ReportSummary & {
  content_md: string;
  citations: { ref_no: number; article_id: number; title: string; url: string; published_at?: string | null }[];
};

export function listReports(params: Record<string, string | number | undefined> = {}): Promise<{
  items: ReportSummary[];
  limit: number;
  offset: number;
}> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "") qs.set(key, String(value));
  });
  return apiFetch(`/api/v1/reports?${qs.toString()}`);
}

export function getReport(id: number): Promise<ReportDetail> {
  return apiFetch<ReportDetail>(`/api/v1/reports/${id}`);
}

export function createReport(reportType: "daily" | "weekly", focus?: string): Promise<{ run_id: number; status: string }> {
  return apiFetch("/api/v1/reports", {
    method: "POST",
    body: JSON.stringify({ report_type: reportType, focus: focus || undefined }),
  });
}

export function publishReport(id: number): Promise<ReportDetail> {
  return apiFetch(`/api/v1/reports/${id}/publish`, { method: "POST" });
}

export type Source = {
  id: number;
  name: string;
  source_type: string;
  homepage_url: string;
  feed_url?: string | null;
  fetch_method: string;
  credibility_tier: number;
  source_weight: number;
  fetch_interval_minutes: number;
  enabled: boolean;
  robots_allowed: boolean;
  last_status?: string | null;
  last_fetched_at?: string | null;
  consecutive_failures: number;
};

export function listSources(): Promise<{ items: Source[]; total: number }> {
  return apiFetch("/api/v1/sources");
}

export function updateSource(id: number, body: { enabled?: boolean; fetch_interval_minutes?: number }): Promise<Source> {
  return apiFetch(`/api/v1/sources/${id}`, { method: "PATCH", body: JSON.stringify(body) });
}

export function triggerCrawl(id: number): Promise<{ enqueued: boolean }> {
  return apiFetch(`/api/v1/sources/${id}/crawl`, { method: "POST" });
}

export type PendingReviews = {
  reports: { id: number; title: string; report_type: string; status: string; period_start?: string | null; period_end?: string | null }[];
  articles: { id: number; title: string; category?: string | null; final_score?: number | null; status: string }[];
};

export function pendingReviews(): Promise<PendingReviews> {
  return apiFetch("/api/v1/reviews/pending");
}

export function submitReview(body: {
  target_type: "article" | "report";
  target_id: number;
  verdict: "pass" | "fail" | "needs_revision";
  details?: Record<string, unknown>;
}): Promise<{ target_status: string }> {
  return apiFetch("/api/v1/reviews", { method: "POST", body: JSON.stringify(body) });
}

export type RunItem = {
  id: number;
  goal: string;
  status: string;
  trigger_type: string;
  tokens_used: number;
  error?: string | null;
  created_at?: string | null;
  finished_at?: string | null;
  plan?: { intent?: string; nodes?: unknown[] } | null;
};

export function listRuns(status?: string): Promise<{ items: RunItem[] }> {
  const qs = status ? `?status=${status}` : "";
  return apiFetch(`/api/v1/runs${qs}`);
}

export function createRun(goal: string): Promise<RunItem> {
  return apiFetch("/api/v1/runs", { method: "POST", body: JSON.stringify({ goal }) });
}

export type RunStep = {
  step_no: number;
  agent_name: string;
  tool_name?: string | null;
  status: string;
  tokens_in?: number | null;
  tokens_out?: number | null;
  latency_ms?: number | null;
  input?: unknown;
  output?: unknown;
  error?: string | null;
  created_at?: string | null;
};

export function listRunSteps(id: number): Promise<{ items: RunStep[] }> {
  return apiFetch(`/api/v1/runs/${id}/steps`);
}
