import { useQuery } from "@tanstack/react-query";

import { ApiError, api } from "../api/client";
import { ActivityChart } from "../components/ActivityChart";
import { FilterBar } from "../components/FilterBar";
import { KpiRow } from "../components/KpiRow";
import { ModelBreakdownTable } from "../components/ModelBreakdownTable";
import { PersonTable } from "../components/PersonTable";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { SpendByModelChart } from "../components/SpendByModelChart";
import { TokenTrendChart } from "../components/TokenTrendChart";
import { useDashboardFilters } from "../hooks/useDashboardFilters";

export function AIUsagePage() {
  const filters = useDashboardFilters();
  const params = { sprint: filters.sprint, squad: filters.squad, product: filters.product, since: filters.since, until: filters.until };

  const kpisQ = useQuery({ queryKey: ["kpis", params], queryFn: () => api.kpis(params) });
  const spendQ = useQuery({ queryKey: ["spendByModel", params], queryFn: () => api.spendByModel(params) });
  const trendQ = useQuery({ queryKey: ["tokenTrend", params], queryFn: () => api.tokenTrend(params) });
  const activityQ = useQuery({ queryKey: ["activity", params], queryFn: () => api.tokensByActivity(params) });
  const breakdownQ = useQuery({ queryKey: ["modelBreakdown", params], queryFn: () => api.modelBreakdown(params) });
  const peopleQ = useQuery({ queryKey: ["people", params], queryFn: () => api.people(params) });

  // peopleQ is deliberately excluded here: a 403 there (e.g. the
  // `leadership` role, which has no per-person access at all) is expected,
  // permanent behavior for that section — not a whole-page failure. It gets
  // its own local loading/error handling below instead.
  const anyLoading = [kpisQ, spendQ, trendQ, activityQ, breakdownQ].some((q) => q.isLoading);
  const firstError = [kpisQ, spendQ, trendQ, activityQ, breakdownQ].find((q) => q.isError);

  const hasFilters = Boolean(filters.sprint || filters.squad || filters.product || filters.since || filters.until);
  const hasData =
    (kpisQ.data?.active_ai_users ?? 0) > 0 || (breakdownQ.data?.length ?? 0) > 0 || (spendQ.data?.length ?? 0) > 0;

  // §5.9 derived metrics computed client-side from the token-trend series
  // already fetched for the chart above, over whatever filter is applied.
  const tokenTotals = (trendQ.data ?? []).reduce(
    (acc, p) => ({
      billable: acc.billable + p.billable_input,
      cached: acc.cached + p.cached_input,
      output: acc.output + p.output_tokens,
    }),
    { billable: 0, cached: 0, output: 0 },
  );
  const cachedInputShare =
    tokenTotals.cached + tokenTotals.billable > 0 ? tokenTotals.cached / (tokenTotals.cached + tokenTotals.billable) : null;
  const totalTokens = tokenTotals.billable + tokenTotals.cached + tokenTotals.output;
  const costPerMtok = kpisQ.data && totalTokens > 0 ? kpisQ.data.org_spend_usd / (totalTokens / 1e6) : null;

  return (
    <div className="page">
      <h1>AI Usage</h1>
      <FilterBar filters={filters} />

      {anyLoading && <LoadingState label="Loading dashboard..." />}

      {!anyLoading && firstError && (
        <ErrorState message={firstError.error instanceof Error ? firstError.error.message : "Failed to load dashboard data"} />
      )}

      {!anyLoading && !firstError && !hasData && (
        <EmptyState message={hasFilters ? "No data matches these filters." : "No data — connect a source and run a sync."} />
      )}

      {!anyLoading && !firstError && hasData && (
        <>
          {kpisQ.data && <KpiRow kpis={kpisQ.data} cachedInputShare={cachedInputShare} costPerMtok={costPerMtok} />}

          <div className="chart-grid">
            <section className="panel">
              <h2>Spend by model, per sprint</h2>
              {spendQ.data && spendQ.data.length > 0 ? <SpendByModelChart points={spendQ.data} /> : <EmptyState message="No spend data for this filter." />}
            </section>

            <section className="panel">
              <h2>Token consumption trend</h2>
              {trendQ.data && trendQ.data.length > 0 ? <TokenTrendChart points={trendQ.data} /> : <EmptyState message="No token data for this filter." />}
            </section>

            <section className="panel">
              <h2>Where tokens go</h2>
              {activityQ.data && activityQ.data.length > 0 ? <ActivityChart points={activityQ.data} /> : <EmptyState message="No activity data for this filter." />}
            </section>
          </div>

          <section className="panel">
            <h2>Model &amp; vendor breakdown</h2>
            {breakdownQ.data && breakdownQ.data.length > 0 ? (
              <ModelBreakdownTable rows={breakdownQ.data} />
            ) : (
              <EmptyState message="No model data for this filter." />
            )}
          </section>

          <section className="panel">
            <h2>Per-person</h2>
            {peopleQ.isLoading ? (
              <LoadingState label="Loading per-person data..." />
            ) : peopleQ.isError && peopleQ.error instanceof ApiError && peopleQ.error.status === 403 ? (
              <EmptyState message="Per-person rows aren't available for your role." />
            ) : peopleQ.isError ? (
              <ErrorState message={peopleQ.error instanceof Error ? peopleQ.error.message : "Could not load per-person data"} />
            ) : peopleQ.data && peopleQ.data.length > 0 ? (
              <PersonTable rows={peopleQ.data} />
            ) : (
              <EmptyState message="No per-person rows visible for your role and this filter." />
            )}
          </section>
        </>
      )}
    </div>
  );
}
