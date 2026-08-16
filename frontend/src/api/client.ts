import type {
  ActivityTokens,
  ConnectorCard,
  FilterOptions,
  KpiSummary,
  LoginResponse,
  ModelBreakdownRow,
  PersonRow,
  ReferenceSyncResponse,
  SampleAccount,
  SpendByModelPoint,
  SyncListItemLike,
  SyncStartResponse,
  SyncStatusResponse,
  TokenTrendPoint,
} from "./types";

const BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const TOKEN_KEY = "qm_token";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((options.headers as Record<string, string> | undefined) ?? {}),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${BASE_URL}${path}`, { ...options, headers });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      // response wasn't JSON; keep statusText
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function buildQuery(params: Record<string, string | number | null | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined && v !== "") sp.set(k, String(v));
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

export interface DashboardFilterParams {
  sprint?: number | null;
  squad?: string | null;
  product?: string | null;
  since?: string | null;
  until?: string | null;
  [key: string]: string | number | null | undefined;
}

export const api = {
  login: (email: string) =>
    request<LoginResponse>("/auth/login", { method: "POST", body: JSON.stringify({ email }) }),

  sampleAccounts: () => request<SampleAccount[]>("/auth/sample-accounts"),

  filters: () => request<FilterOptions>("/dashboard/filters"),

  kpis: (params: DashboardFilterParams) => request<KpiSummary>(`/dashboard/kpis${buildQuery(params)}`),

  spendByModel: (params: DashboardFilterParams) =>
    request<SpendByModelPoint[]>(`/dashboard/spend-by-model${buildQuery(params)}`),

  tokenTrend: (params: DashboardFilterParams) =>
    request<TokenTrendPoint[]>(`/dashboard/token-trend${buildQuery(params)}`),

  tokensByActivity: (params: DashboardFilterParams) =>
    request<ActivityTokens[]>(`/dashboard/tokens-by-activity${buildQuery(params)}`),

  modelBreakdown: (params: DashboardFilterParams) =>
    request<ModelBreakdownRow[]>(`/dashboard/model-breakdown${buildQuery(params)}`),

  people: (params: DashboardFilterParams & { sort?: string }) =>
    request<PersonRow[]>(`/dashboard/people${buildQuery(params)}`),

  startSync: () => request<SyncStartResponse>("/sync", { method: "POST" }),

  syncReferenceOnly: () => request<ReferenceSyncResponse>("/sync/reference", { method: "POST" }),

  syncStatus: (id: string) => request<SyncStatusResponse>(`/sync/${id}`),

  syncList: () => request<SyncListItemLike[]>("/sync"),

  integrations: () => request<ConnectorCard[]>("/integrations"),
};
