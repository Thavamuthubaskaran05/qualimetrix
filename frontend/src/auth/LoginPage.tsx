import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError, api } from "../api/client";
import { useAuth } from "./AuthContext";

const ROLE_LABELS: Record<string, string> = {
  member: "Member",
  squad_lead: "Team Lead",
  manager: "Manager",
  leadership: "Leadership",
};

export function LoginPage() {
  const { login, loading, error } = useAuth();
  const [email, setEmail] = useState("");
  const navigate = useNavigate();

  const referenceSync = useMutation({ mutationFn: api.syncReferenceOnly });
  // Unauthenticated on purpose — see backend/app/routers/auth.py — so this
  // works even before anyone has signed in once.
  const accountsQ = useQuery({ queryKey: ["sampleAccounts"], queryFn: api.sampleAccounts });

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await login(email);
    navigate("/ai-usage");
  };

  // On a brand-new database, `people` is empty until a sync has run at
  // least once, so login would 404 for every email. Surface that
  // specifically, with a one-click fix, instead of a generic error.
  const isFirstTimeError = error !== null && error.toLowerCase().includes("no such person");

  return (
    <div className="login-page">
      <form className="login-card" onSubmit={onSubmit}>
        <h1>QualiMetrix</h1>
        <p className="muted">Dev login — enter a seeded person's email.</p>
        <input
          type="email"
          placeholder="e.g. rania.n@qualimetrix.io"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <button type="submit" disabled={loading}>
          {loading ? "Signing in..." : "Sign in"}
        </button>
        {error && <p className="error-text">{error}</p>}

        {(isFirstTimeError || referenceSync.isSuccess || referenceSync.isPending) && (
          <div className="first-time-setup">
            <p className="muted">
              {referenceSync.isSuccess
                ? `Loaded ${referenceSync.data.people} people, ${referenceSync.data.sprints} sprints, ${referenceSync.data.pricing} pricing rows. You can sign in now.`
                : "No people loaded yet — this looks like a fresh database."}
            </p>
            {!referenceSync.isSuccess && (
              <button
                type="button"
                className="ghost"
                onClick={() => referenceSync.mutate()}
                disabled={referenceSync.isPending}
              >
                {referenceSync.isPending ? "Loading reference data..." : "First time here? Load reference data"}
              </button>
            )}
            {referenceSync.isError && (
              <p className="error-text">
                {referenceSync.error instanceof ApiError ? referenceSync.error.message : "Could not reach the backend/source API."}
              </p>
            )}
          </div>
        )}
      </form>

      {accountsQ.data && accountsQ.data.length > 0 && (
        <div className="sample-accounts-card">
          <h2>Try a role</h2>
          <p className="muted">Click an email to fill it in above, then sign in.</p>
          <p className="muted">
            Every role sees the org-wide charts (spend, tokens, KPIs) below — what differs per role is per-person visibility, shown for each below.
          </p>
          <div className="sample-accounts-list">
            {accountsQ.data.map((acct) => (
              <button
                key={acct.dashboard_role}
                type="button"
                className="sample-account-row"
                onClick={() => setEmail(acct.email)}
              >
                <div className="sample-account-row-header">
                  <span className="sample-account-role">{ROLE_LABELS[acct.dashboard_role] ?? acct.dashboard_role}</span>
                  <span className="sample-account-email">{acct.email}</span>
                </div>
                <span className="muted">Sees: {acct.can_view}</span>
                <span className={acct.can_do.toLowerCase().startsWith("nothing") ? "muted" : "can-do-highlight"}>
                  Can do: {acct.can_do}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
