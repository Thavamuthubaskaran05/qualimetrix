export interface LoginResponse {
  access_token: string;
  token_type: string;
  employee_id: string;
  full_name: string;
  role: string;
  squad: string;
  dashboard_role: "member" | "squad_lead" | "manager" | "leadership";
}

export interface SampleAccount {
  dashboard_role: "member" | "squad_lead" | "manager" | "leadership";
  email: string;
  full_name: string;
  squad: string;
  can_view: string;
  can_do: string;
}

export interface SprintInfo {
  sprint_number: number;
  name: string;
  start_date: string;
  end_date: string;
}

export interface FilterOptions {
  sprints: SprintInfo[];
  squads: string[];
  products: string[];
}

export interface KpiSummary {
  org_spend_usd: number;
  active_ai_users: number;
  avg_accept_rate: number;
  adoption_skew: number | null;
  unmapped_spend_usd: number;
  unmapped_event_count: number;
  budget_cap_usd: number;
  budget_pace_pct: number | null;
}

export interface SpendByModelPoint {
  sprint_number: number;
  model_key: string;
  vendor: string;
  cost_usd: number;
}

export interface TokenTrendPoint {
  sprint_number: number;
  billable_input: number;
  cached_input: number;
  output_tokens: number;
}

export interface ActivityTokens {
  activity: string;
  total_tokens: number;
  total_cost_usd: number;
}

export interface ModelBreakdownRow {
  model_key: string;
  vendor: string;
  total_tokens: number;
  request_count: number;
  cost_usd: number;
  avg_latency_ms: number | null;
  accept_rate: number | null;
}

export interface PersonRow {
  employee_id: string;
  full_name: string;
  role: string;
  squad: string;
  top_model: string | null;
  total_tokens: number;
  cost_usd: number;
  accept_rate: number | null;
}

export interface ReferenceSyncResponse {
  people: number;
  sprints: number;
  pricing: number;
}

export interface SyncStartResponse {
  id: string;
  status: string;
}

export interface SyncStatusResponse {
  id: string;
  status: "running" | "succeeded" | "failed";
  next_cursor: string | null;
  started_at: string;
  finished_at: string | null;
  events_fetched: number;
  duplicates_dropped: number;
  valid_ingested: number;
  quarantined: number;
  quarantined_by_reason: Record<string, number>;
  last_error: string | null;
  duration_seconds: number | null;
}

export interface SyncListItemLike {
  id: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  events_fetched: number;
  duplicates_dropped: number;
  valid_ingested: number;
  quarantined: number;
  quarantined_by_reason: Record<string, number>;
  last_error: string | null;
}

export interface ConnectorCard {
  name: string;
  connected: boolean;
  live: boolean;
  last_sync_at: string | null;
  last_sync_outcome: string | null;
}

export interface ApiErrorBody {
  detail: string;
}
