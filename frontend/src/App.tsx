import { useQueryClient } from "@tanstack/react-query";
import { Navigate, NavLink, Route, Routes, useNavigate } from "react-router-dom";

import { useAuth } from "./auth/AuthContext";
import { LoginPage } from "./auth/LoginPage";
import { AIUsagePage } from "./pages/AIUsage";
import { IntegrationsPage } from "./pages/Integrations";

function ProtectedLayout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  if (!user) return <Navigate to="/login" replace />;

  const onLogout = () => {
    logout();
    // Drop any cached dashboard/per-person data so a different person
    // logging in on the same browser never briefly sees the previous
    // user's (role-scoped) data before it refetches.
    queryClient.clear();
    navigate("/login", { replace: true });
  };

  return (
    <div className="app-shell">
      <nav className="top-nav">
        <span className="brand">QualiMetrix</span>
        <NavLink to="/ai-usage" className={({ isActive }) => (isActive ? "active" : "")}>
          AI Usage
        </NavLink>
        {/* Integrations (connector status + triggering a sync) is a
            manager-only area. The nav link is hidden for other roles for
            clarity, and the route itself redirects away below in case
            someone navigates to /integrations directly — the backend's
            403 on POST /sync is the real enforcement either way. */}
        {user.dashboard_role === "manager" && (
          <NavLink to="/integrations" className={({ isActive }) => (isActive ? "active" : "")}>
            Integrations
          </NavLink>
        )}
        <span className="nav-spacer" />
        <span className="muted">
          {user.full_name} · {user.dashboard_role}
        </span>
        <button type="button" className="ghost" onClick={onLogout}>
          Log out
        </button>
      </nav>
      <main>{children}</main>
    </div>
  );
}

function ManagerOnlyLayout({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  if (user && user.dashboard_role !== "manager") return <Navigate to="/ai-usage" replace />;
  return <ProtectedLayout>{children}</ProtectedLayout>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/ai-usage"
        element={
          <ProtectedLayout>
            <AIUsagePage />
          </ProtectedLayout>
        }
      />
      <Route
        path="/integrations"
        element={
          <ManagerOnlyLayout>
            <IntegrationsPage />
          </ManagerOnlyLayout>
        }
      />
      <Route path="*" element={<Navigate to="/ai-usage" replace />} />
    </Routes>
  );
}
