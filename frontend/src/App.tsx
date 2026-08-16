import { Navigate, NavLink, Route, Routes } from "react-router-dom";

import { useAuth } from "./auth/AuthContext";
import { LoginPage } from "./auth/LoginPage";
import { AIUsagePage } from "./pages/AIUsage";
import { IntegrationsPage } from "./pages/Integrations";

function ProtectedLayout({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;

  return (
    <div className="app-shell">
      <nav className="top-nav">
        <span className="brand">QualiMetrix</span>
        <NavLink to="/ai-usage" className={({ isActive }) => (isActive ? "active" : "")}>
          AI Usage
        </NavLink>
        <NavLink to="/integrations" className={({ isActive }) => (isActive ? "active" : "")}>
          Integrations
        </NavLink>
        <span className="nav-spacer" />
        <span className="muted">
          {user.full_name} · {user.dashboard_role}
        </span>
      </nav>
      <main>{children}</main>
    </div>
  );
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
          <ProtectedLayout>
            <IntegrationsPage />
          </ProtectedLayout>
        }
      />
      <Route path="*" element={<Navigate to="/ai-usage" replace />} />
    </Routes>
  );
}
