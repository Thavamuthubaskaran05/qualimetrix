import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { ApiError, api } from "../api/client";
import { ErrorState, LoadingState } from "../components/StateViews";

function fmtDate(iso: string | null): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString();
}

function ReasonChips({ byReason }: { byReason: Record<string, number> | undefined }) {
  const entries = Object.entries(byReason ?? {}).filter(([, count]) => count > 0);
  if (entries.length === 0) return <span className="muted">—</span>;
  return (
    <div className="reason-chips">
      {entries.map(([reason, count]) => (
        <span key={reason} className="reason-chip">
          {reason.replace(/_/g, " ")}: {count.toLocaleString()}
        </span>
      ))}
    </div>
  );
}

export function IntegrationsPage() {
  const queryClient = useQueryClient();
  const [activeRunId, setActiveRunId] = useState<string | null>(null);

  const integrationsQ = useQuery({ queryKey: ["integrations"], queryFn: api.integrations });
  const historyQ = useQuery({ queryKey: ["syncHistory"], queryFn: api.syncList, refetchInterval: activeRunId ? 2000 : false });

  const runStatusQ = useQuery({
    queryKey: ["syncStatus", activeRunId],
    queryFn: () => api.syncStatus(activeRunId!),
    enabled: Boolean(activeRunId),
    refetchInterval: (query) => (query.state.data?.status === "running" ? 1000 : false),
  });

  useEffect(() => {
    if (runStatusQ.data && runStatusQ.data.status !== "running") {
      queryClient.invalidateQueries({ queryKey: ["integrations"] });
      queryClient.invalidateQueries({ queryKey: ["syncHistory"] });
    }
  }, [runStatusQ.data?.status, queryClient]);

  const startSync = useMutation({
    mutationFn: api.startSync,
    onSuccess: (resp) => {
      setActiveRunId(resp.id);
      queryClient.invalidateQueries({ queryKey: ["syncHistory"] });
    },
  });

  if (integrationsQ.isLoading) return <LoadingState label="Loading integrations..." />;
  if (integrationsQ.isError) {
    return <ErrorState message={integrationsQ.error instanceof Error ? integrationsQ.error.message : "Failed to load integrations"} />;
  }

  const cards = integrationsQ.data ?? [];
  const isRunning = runStatusQ.data?.status === "running" || startSync.isPending;

  return (
    <div className="page">
      <h1>Integrations</h1>

      <div className="connector-grid">
        {cards.map((card) => (
          <div key={card.name} className={`connector-card ${card.connected ? "connected" : "not-configured"}`}>
            <div className="connector-card-header">
              <h3>{card.name}</h3>
              <span className={`badge ${card.connected ? "badge-green" : "badge-gray"}`}>
                {card.connected ? "Connected" : "Not configured"}
              </span>
            </div>

            {card.live ? (
              <>
                <p className="muted">Last sync: {fmtDate(card.last_sync_at)}</p>
                <p className="muted">Outcome: {card.last_sync_outcome ?? "—"}</p>
                <button type="button" onClick={() => startSync.mutate()} disabled={isRunning}>
                  {isRunning ? "Syncing..." : "Sync now"}
                </button>
                {startSync.isError && (
                  <p className="error-text">
                    {startSync.error instanceof ApiError && startSync.error.status === 403
                      ? "Only the manager role can trigger a sync."
                      : startSync.error instanceof Error
                        ? startSync.error.message
                        : "Could not start sync."}
                  </p>
                )}
                {runStatusQ.data && (
                  <div className="sync-progress">
                    <p>
                      Status: <strong>{runStatusQ.data.status}</strong>
                    </p>
                    <p>
                      Fetched {runStatusQ.data.events_fetched.toLocaleString()} · valid {runStatusQ.data.valid_ingested.toLocaleString()} ·
                      duplicates {runStatusQ.data.duplicates_dropped.toLocaleString()} · quarantined {runStatusQ.data.quarantined.toLocaleString()}
                    </p>
                    {runStatusQ.data.quarantined > 0 && (
                      <>
                        <p className="muted" style={{ marginBottom: 2 }}>Quarantined by reason:</p>
                        <ReasonChips byReason={runStatusQ.data.quarantined_by_reason} />
                      </>
                    )}
                    {runStatusQ.data.last_error && <p className="error-text">{runStatusQ.data.last_error}</p>}
                  </div>
                )}
              </>
            ) : (
              <p className="muted">Not configured — out of scope for this build.</p>
            )}
          </div>
        ))}
      </div>

      <section className="panel">
        <h2>Recent sync history</h2>
        {historyQ.data && historyQ.data.length > 0 ? (
          <table className="data-table">
            <thead>
              <tr>
                <th>Started</th>
                <th>Status</th>
                <th>Events fetched</th>
                <th>Duplicates dropped</th>
                <th>Quarantined</th>
                <th>Quarantined by reason</th>
                <th>Error</th>
              </tr>
            </thead>
            <tbody>
              {historyQ.data.map((run) => (
                <tr key={run.id}>
                  <td>{fmtDate(run.started_at)}</td>
                  <td>{run.status}</td>
                  <td>{run.events_fetched.toLocaleString()}</td>
                  <td>{run.duplicates_dropped.toLocaleString()}</td>
                  <td>{run.quarantined.toLocaleString()}</td>
                  <td>
                    <ReasonChips byReason={run.quarantined_by_reason} />
                  </td>
                  <td>{run.last_error ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">No syncs yet.</p>
        )}
      </section>
    </div>
  );
}
