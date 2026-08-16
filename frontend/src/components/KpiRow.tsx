import type { KpiSummary } from "../api/types";

function fmtUsd(n: number): string {
  return n.toLocaleString(undefined, { style: "currency", currency: "USD", maximumFractionDigits: 0 });
}

function fmtPct(n: number): string {
  return `${(n * 100).toFixed(1)}%`;
}

export function KpiRow({ kpis }: { kpis: KpiSummary }) {
  const paceLabel = kpis.budget_pace_pct === null ? "—" : `${kpis.budget_pace_pct.toFixed(0)}%`;
  const paceOver = (kpis.budget_pace_pct ?? 0) > 100;

  return (
    <div className="kpi-row">
      <div className="kpi-card">
        <span className="kpi-label">Org AI spend</span>
        <span className="kpi-value">{fmtUsd(kpis.org_spend_usd)}</span>
      </div>
      <div className="kpi-card">
        <span className="kpi-label">Active AI users</span>
        <span className="kpi-value">{kpis.active_ai_users}</span>
      </div>
      <div className="kpi-card">
        <span className="kpi-label">Avg accept rate</span>
        <span className="kpi-value">{fmtPct(kpis.avg_accept_rate)}</span>
      </div>
      <div className="kpi-card">
        <span className="kpi-label">Adoption skew</span>
        <span className="kpi-value">{kpis.adoption_skew === null ? "—" : `${kpis.adoption_skew.toFixed(1)}x`}</span>
      </div>
      <div className={`kpi-card ${paceOver ? "kpi-warning" : ""}`}>
        <span className="kpi-label">Budget pace (cap {fmtUsd(kpis.budget_cap_usd)}/sprint)</span>
        <span className="kpi-value">{paceLabel}</span>
      </div>
      {kpis.unmapped_event_count > 0 && (
        <div className="kpi-card kpi-muted">
          <span className="kpi-label">Unmapped identities</span>
          <span className="kpi-value">{fmtUsd(kpis.unmapped_spend_usd)}</span>
          <span className="kpi-sub">{kpis.unmapped_event_count} events not attributable to a person</span>
        </div>
      )}
    </div>
  );
}
