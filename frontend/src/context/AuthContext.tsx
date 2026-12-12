import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { api } from "../services/api";
import type { Team, User } from "../types/api";

interface AuthContextValue {
  user: User | null;
  teams: Team[];
  activeTeam: Team | null;
  setActiveTeamId: (teamId: string) => void;
  isLoading: boolean;
  demoMode: boolean;
  enterDemoMode: () => void;
  exitDemoMode: () => void;
  logout: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const DEMO_USER: User = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "muhammad@evidentapi.demo",
  is_active: true,
  email_verified_at: null,
  created_at: new Date().toISOString(),
};

const DEMO_TEAM: Team = {
  id: "00000000-0000-0000-0000-000000000010",
  name: "EvidentAPI Demo",
  slug: "evidentapi-demo",
  created_at: new Date().toISOString(),
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [demoMode, setDemoMode] = useState<boolean>(
    () => localStorage.getItem("evident_demo_mode") === "1",
  );
  const [selectedTeamId, setSelectedTeamId] = useState<string | null>(() =>
    localStorage.getItem("evident_active_team"),
  );

  const meQuery = useQuery({
    queryKey: ["auth", "me"],
    queryFn: api.auth.me,
    enabled: !demoMode,
    retry: false,
  });

  const teamsQuery = useQuery({
    queryKey: ["teams"],
    queryFn: api.teams.list,
    enabled: !demoMode && Boolean(meQuery.data),
    retry: false,
  });

  const user = demoMode ? DEMO_USER : (meQuery.data ?? null);
  const teams = useMemo(
    () => (demoMode ? [DEMO_TEAM] : (teamsQuery.data ?? [])),
    [demoMode, teamsQuery.data],
  );

  const activeTeam = useMemo(() => {
    if (teams.length === 0) return null;
    return teams.find((t) => t.id === selectedTeamId) ?? teams[0];
  }, [teams, selectedTeamId]);

  useEffect(() => {
    if (activeTeam) {
      localStorage.setItem("evident_active_team", activeTeam.id);
    }
  }, [activeTeam]);

  const setActiveTeamId = useCallback((teamId: string) => {
    setSelectedTeamId(teamId);
    localStorage.setItem("evident_active_team", teamId);
  }, []);

  const enterDemoMode = useCallback(() => {
    localStorage.setItem("evident_demo_mode", "1");
    setDemoMode(true);
  }, []);

  const exitDemoMode = useCallback(() => {
    localStorage.removeItem("evident_demo_mode");
    setDemoMode(false);
    void queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
  }, [queryClient]);

  const logout = useCallback(async () => {
    if (demoMode) {
      exitDemoMode();
      return;
    }
    await api.auth.logout();
    queryClient.clear();
    await queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
  }, [demoMode, exitDemoMode, queryClient]);

  const refreshSession = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
    await queryClient.invalidateQueries({ queryKey: ["teams"] });
  }, [queryClient]);

  const value: AuthContextValue = {
    user,
    teams,
    activeTeam,
    setActiveTeamId,
    isLoading: !demoMode && meQuery.isLoading,
    demoMode,
    enterDemoMode,
    exitDemoMode,
    logout,
    refreshSession,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
