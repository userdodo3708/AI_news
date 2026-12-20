import {
  clearAuthSession,
  getAccessToken,
  getRefreshToken,
  saveAuthSession,
  type AuthUser,
  type TokenResponse,
} from "./auth";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export type HealthResponse = { status: string; version: string };

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/healthz", { signal });
}

let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return null;
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const resp = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refreshToken }),
          cache: "no-store",
        });
        if (!resp.ok) {
          clearAuthSession();
          return null;
        }
        const session = (await resp.json()) as TokenResponse;
        saveAuthSession(session);
        return session.access_token;
      } catch {
        return null;
      } finally {
        refreshInFlight = null;
      }
    })();
  }
  return refreshInFlight;
}

function buildHeaders(init: RequestInit | undefined, token: string | null): Headers {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return headers;
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const isAuthEndpoint = path.startsWith("/api/v1/auth/");
  const request = (token: string | null) =>
    fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: buildHeaders(init, isAuthEndpoint ? null : token),
      cache: "no-store",
    });

  let resp = await request(getAccessToken());
  if (resp.status === 401 && !isAuthEndpoint) {
    const refreshed = await refreshAccessToken();
    if (refreshed) resp = await request(refreshed);
  }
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

export function loginRequest(email: string, password: string): Promise<TokenResponse> {
  return apiFetch<TokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function fetchMe(): Promise<AuthUser> {
  return apiFetch<AuthUser>("/api/v1/me");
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

export type RecommendationInfo = { level: string; is_featured: boolean; reasons: string[] };

export type RecommendedArticle = Article & {
  event?: {
    id: number;
    title: string;
    verification_status: string;
    article_count?: number;
    source_count?: number;
  } | null;
  recommendation: RecommendationInfo;
  interpretation_report_id?: number | null;
};

export type RecommendedList = {
  items: RecommendedArticle[];
  total: number;
  limit: number;
  min_score: number;
  days: number;
  featured_threshold: number;
};

export function listRecommendedArticles(
  params: Record<string, string | number | undefined> = {},
): Promise<RecommendedList> {
  return apiFetch<RecommendedList>(`/api/v1/articles/recommended?${qs(params)}`);
}

export type ArticleInterpretationData = {
  headline: string;
  what_happened: string;
  why_it_matters: string[];
  key_points: { point: string; evidence: string }[];
  who_should_care: string[];
  reliability_note: string;
  recommendation: string;
  evidence_dropped?: number;
  downgraded_for_verification?: boolean;
  prompt_version?: string;
};

export type ArticleInterpretation = {
  article_id: number;
  report_id: number;
  status: string;
  report_type?: string;
  title?: string;
  generation_method: string;
  degraded_reason?: string | null;
  model_version?: string | null;
  prompt_version?: string;
  tokens_in?: number;
  tokens_out?: number;
  run_id?: number;
  interpretation: ArticleInterpretationData;
  content_md: string;
  citations: { ref_no: number; article_id: number; title: string; url: string; published_at?: string | null }[];
  review?: { verdict: string; checks: unknown[] };
};

export function getArticleInterpretation(id: number): Promise<ArticleInterpretation> {
  return apiFetch<ArticleInterpretation>(`/api/v1/articles/${id}/interpretation`);
}

export function interpretArticle(id: number): Promise<ArticleInterpretation> {
  return apiFetch<ArticleInterpretation>(`/api/v1/articles/${id}/interpret`, { method: "POST" });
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

export function createReport(
  reportType: "daily" | "weekly" | "topic",
  focus?: string,
  topicId?: number,
): Promise<{ run_id: number; status: string }> {
  return apiFetch("/api/v1/reports", {
    method: "POST",
    body: JSON.stringify({
      report_type: reportType,
      focus: focus || undefined,
      topic_id: topicId ?? undefined,
    }),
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

// ----------------------------------------------------------- 二期：知识/实体/趋势
function qs(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "") search.set(key, String(value));
  });
  return search.toString();
}

export type KnowledgeItemSummary = {
  id: number;
  kind: string;
  title: string;
  content: string;
  status: string;
  entity_id?: number | null;
  entity_name?: string | null;
  topic_id?: number | null;
  topic_name?: string | null;
  confidence?: number | null;
  citation_count?: number;
  supersedes_id?: number | null;
  valid_from?: string | null;
  valid_to?: string | null;
  updated_at?: string | null;
};

export type KnowledgeDetail = KnowledgeItemSummary & {
  citations: {
    article_id: number;
    article_title: string;
    article_url: string;
    chunk_id?: number | null;
    quote?: string | null;
    stance: string;
  }[];
};

export function listKnowledge(
  params: Record<string, string | number | undefined> = {},
): Promise<{ total: number; items: KnowledgeItemSummary[] }> {
  return apiFetch(`/api/v1/knowledge?${qs(params)}`);
}

export function getKnowledge(id: number): Promise<KnowledgeDetail> {
  return apiFetch(`/api/v1/knowledge/${id}`);
}

export type TopicSummary = {
  id: number;
  name: string;
  slug: string;
  status: string;
  origin: string;
  is_emerging: boolean;
  keywords: string[];
  article_count: number;
};

export function listTopics(params: Record<string, string | number | undefined> = {}): Promise<{
  total: number;
  items: TopicSummary[];
}> {
  return apiFetch(`/api/v1/topics?${qs(params)}`);
}

export type TrendSignal = {
  id: number;
  trend_type: string;
  topic_id?: number | null;
  topic_name?: string | null;
  entity_id?: number | null;
  entity_name?: string | null;
  period_start: string;
  period_end: string;
  strength?: number | null;
  explanation?: string | null;
  evidence: { article_id?: number; event_id?: number }[];
  detector_version: string;
};

export type TopicMetric = {
  topic_id: number;
  metric_date: string;
  event_count: number;
  article_count: number;
  weighted_score: number;
  source_count: number;
  github_stars_delta: number;
  discussion_count: number;
  heat_score: number;
  growth_rate_7d?: number | null;
  heat_formula_version: string;
};

export type TrendOverview = {
  latest_metric_date?: string | null;
  top_topics: (TopicMetric & { topic_name: string; slug: string })[];
  top_entities: { entity_id: number; entity_name: string; heat_score: number; growth_rate_7d?: number | null }[];
  latest_signals: TrendSignal[];
  counts: { topics?: number; entities?: number; signals?: number };
};

export function getTrendOverview(days = 7): Promise<TrendOverview> {
  return apiFetch(`/api/v1/trends/overview?days=${days}`);
}

export function listTrendSignals(params: Record<string, string | number | undefined> = {}): Promise<{
  total: number;
  items: TrendSignal[];
}> {
  return apiFetch(`/api/v1/trends/signals?${qs(params)}`);
}

export function getTopicMetrics(params: Record<string, string | number | undefined>): Promise<{
  topic_id: number;
  topic_name: string;
  items: TopicMetric[];
}> {
  return apiFetch(`/api/v1/trends/metrics/topics?${qs(params)}`);
}

export type EntitySummary = {
  id: number;
  name: string;
  canonical_name: string;
  entity_type: string;
  aliases: string[];
  mention_count: number;
};

export function listEntities(params: Record<string, string | number | undefined> = {}): Promise<{
  total: number;
  items: EntitySummary[];
}> {
  return apiFetch(`/api/v1/entities?${qs(params)}`);
}

// ----------------------------------------------------------- 三期：订阅 / 通知 / 图谱
export type Subscription = {
  id: number;
  user_id: number;
  target_type: string;
  topic_id?: number | null;
  entity_id?: number | null;
  source_id?: number | null;
  keyword_query?: string | null;
  target_name?: string | null;
  min_score: number;
  channel: string;
  frequency: string;
  active: boolean;
  created_at?: string | null;
};

export type SubscriptionInput = {
  target_type: string;
  topic_id?: number;
  entity_id?: number;
  source_id?: number;
  keyword_query?: string;
  min_score?: number;
  channel?: string;
  frequency?: string;
  active?: boolean;
};

export function listSubscriptions(params: Record<string, string | number | boolean | undefined> = {}): Promise<{
  total: number;
  items: Subscription[];
}> {
  return apiFetch(`/api/v1/subscriptions?${qs(params)}`);
}

export function createSubscription(payload: SubscriptionInput): Promise<Subscription> {
  return apiFetch("/api/v1/subscriptions", { method: "POST", body: JSON.stringify(payload) });
}

export function updateSubscription(id: number, payload: Partial<SubscriptionInput>): Promise<Subscription> {
  return apiFetch(`/api/v1/subscriptions/${id}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export function deleteSubscription(id: number): Promise<{ deleted: number }> {
  return apiFetch(`/api/v1/subscriptions/${id}`, { method: "DELETE" });
}

export function runSubscriptions(): Promise<{
  match: { created: number; matched: number; skipped_duplicate: number };
  deliver: { sent: number; failed: number; skipped: number };
}> {
  return apiFetch("/api/v1/subscriptions/run", { method: "POST" });
}

export type NotificationItem = {
  id: number;
  subscription_id: number;
  status: string;
  channel: string;
  error?: string | null;
  article_id?: number | null;
  article_title?: string | null;
  article_url?: string | null;
  payload_article?: { title?: string; url?: string; summary?: string; final_score?: number };
  created_at?: string | null;
  read_at?: string | null;
};

export function listNotifications(params: Record<string, string | number | boolean | undefined> = {}): Promise<{
  total: number;
  unread: number;
  items: NotificationItem[];
}> {
  return apiFetch(`/api/v1/notifications?${qs(params)}`);
}

export function markNotificationsRead(ids?: number[]): Promise<{ updated: number }> {
  return apiFetch("/api/v1/notifications/read", { method: "POST", body: JSON.stringify(ids ? { ids } : {}) });
}

export type GraphNode = { id: number | string; type: string; label: string; entity_type?: string };
export type GraphEdge = { source: number | string; target: number | string; predicate: string; article_id?: number | null };

export function getGraph(params: Record<string, string | number | undefined>): Promise<{
  nodes: GraphNode[];
  edges: GraphEdge[];
}> {
  return apiFetch(`/api/v1/graph?${qs(params)}`);
}

export type EntityDetail = EntitySummary & {
  description?: string | null;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
  knowledge_count: number;
  articles: {
    article_id: number;
    title: string;
    url: string;
    final_score?: number | null;
    role?: string | null;
    mention_count: number;
  }[];
  relations: {
    id: number;
    subject_id: number;
    subject: string;
    predicate: string;
    object_id: number;
    object: string;
    article_id: number;
  }[];
};

export function getEntityDetail(id: number): Promise<EntityDetail> {
  return apiFetch(`/api/v1/entities/${id}`);
}
