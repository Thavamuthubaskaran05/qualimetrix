import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError, api } from "../api/client";
import { useAuth } from "./AuthContext";

export function LoginPage() {
  const { login, loading, error } = useAuth();
  const [email, setEmail] = useState("");
  const navigate = useNavigate();

  const referenceSync = useMutation({ mutationFn: api.syncReferenceOnly });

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
    </div>
  );
}
