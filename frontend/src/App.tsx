import { useQuery } from "@tanstack/react-query";
import { Navigate, Route, Routes } from "react-router";

import { StartupLoader } from "./components/StartupLoader";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import { DEMO_INCIDENTS, DEMO_MONITORS } from "./data/demoData";
import { AppLayout } from "./layouts/AppLayout";
import { AuthPage } from "./pages/AuthPage";
import { DashboardPage } from "./pages/DashboardPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { IntegrationsPage } from "./pages/IntegrationsPage";
import { MonitorsPage } from "./pages/MonitorsPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { StatusPage } from "./pages/StatusPage";
import { api } from "./services/api";

function ProtectedWorkspace() {
  const { user, activeTeam, isLoading, demoMode } = useAuth();

  const monitorsQuery = useQuery({
    queryKey: ["monitors", activeTeam?.id],
    queryFn: () => api.monitors.list(activeTeam!.id),
    enabled: !demoMode && Boolean(activeTeam?.id),
  });

  const incidentsQuery = useQuery({
    queryKey: ["incidents", activeTeam?.id],
    queryFn: () => api.incidents.list(activeTeam!.id),
    enabled: !demoMode && Boolean(activeTeam?.id),
  });

  const monitors = demoMode ? DEMO_MONITORS : (monitorsQuery.data ?? []);
  const incidents = demoMode ? DEMO_INCIDENTS : (incidentsQuery.data ?? []);
  const firstMonitorId = monitors[0]?.id;

  const primarySlaQuery = useQuery({
    queryKey: ["sla-summary", activeTeam?.id, firstMonitorId],
    queryFn: () => api.reports.sla(activeTeam!.id, firstMonitorId!, "daily", "UTC"),
    enabled: !demoMode && Boolean(activeTeam?.id && firstMonitorId),
  });

  if (isLoading) {
    return null;
  }

  if (!user && !demoMode) {
    return <Navigate to="/login" replace />;
  }

  const openIncidentCount = incidents.filter((i) => i.status !== "resolved").length;
  const loadError =
    monitorsQuery.error instanceof Error
      ? monitorsQuery.error.message
      : incidentsQuery.error instanceof Error
        ? incidentsQuery.error.message
        : null;

  return (
    <AppLayout
      openIncidentCount={openIncidentCount}
      monitors={monitors}
      incidents={incidents}
    >
      <Routes>
        <Route
          path="/"
          element={
            <DashboardPage
              monitors={monitors}
              incidents={incidents}
              primarySla={primarySlaQuery.data ?? null}
              isLoading={monitorsQuery.isLoading || incidentsQuery.isLoading}
              error={loadError}
              onRetry={() => {
                void monitorsQuery.refetch();
                void incidentsQuery.refetch();
              }}
            />
          }
        />
        <Route
          path="/monitors"
          element={
            <MonitorsPage
              monitors={monitors}
              incidents={incidents}
              isLoading={monitorsQuery.isLoading}
              error={loadError}
              onRetry={() => {
                void monitorsQuery.refetch();
                void incidentsQuery.refetch();
              }}
            />
          }
        />
        <Route
          path="/incidents"
          element={
            <IncidentsPage
              incidents={incidents}
              monitors={monitors}
              isLoading={incidentsQuery.isLoading}
              error={loadError}
              onRetry={() => {
                void monitorsQuery.refetch();
                void incidentsQuery.refetch();
              }}
            />
          }
        />
        <Route path="/reports" element={<ReportsPage monitors={monitors} />} />
        <Route
          path="/status-page"
          element={<StatusPage monitors={monitors} incidents={incidents} />}
        />
        <Route path="/integrations" element={<IntegrationsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppLayout>
  );
}

function AppShell() {
  const { isLoading } = useAuth();
  return (
    <>
      <StartupLoader isReady={!isLoading} />
      <Routes>
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route path="/*" element={<ProtectedWorkspace />} />
      </Routes>
    </>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <AppShell />
      </AuthProvider>
    </ToastProvider>
  );
}
