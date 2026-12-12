import { useEffect, useMemo, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router";

import { useAuth } from "../context/AuthContext";
import type { Incident, Monitor } from "../types/api";
import {
  ActivityIcon,
  BellIcon,
  FileTextIcon,
  GlobeIcon,
  HomeIcon,
  MenuIcon,
  PuzzleIcon,
  SearchIcon,
  SettingsIcon,
} from "../components/Icons";

interface AppLayoutProps {
  children: ReactNode;
  openIncidentCount: number;
  monitors?: Monitor[];
  incidents?: Incident[];
}

export function AppLayout({
  children,
  openIncidentCount,
  monitors = [],
  incidents = [],
}: AppLayoutProps) {
  const { user, teams, activeTeam, setActiveTeamId, demoMode, exitDemoMode, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
      if (e.key === "Escape") {
        setSearchOpen(false);
        setNotifOpen(false);
        setProfileOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const displayName = useMemo(() => {
    if (!user) return "Guest";
    const local = user.email.split("@")[0] ?? "User";
    return local.charAt(0).toUpperCase() + local.slice(1);
  }, [user]);

  const initials = useMemo(() => {
    if (!user) return "EA";
    const local = user.email.split("@")[0] ?? "EA";
    return local.slice(0, 2).toUpperCase();
  }, [user]);

  const navItems = [
    { to: "/", label: "Dashboard", icon: HomeIcon, end: true },
    { to: "/monitors", label: "Monitors", icon: ActivityIcon },
    {
      to: "/incidents",
      label: "Incidents",
      icon: BellIcon,
      badge: openIncidentCount > 0 ? openIncidentCount : undefined,
    },
    { to: "/reports", label: "Reports", icon: FileTextIcon },
    { to: "/status-page", label: "Status Page", icon: GlobeIcon },
    { to: "/integrations", label: "Integrations", icon: PuzzleIcon },
    { to: "/settings", label: "Settings", icon: SettingsIcon },
  ];

  const searchResults = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return { monitors: monitors.slice(0, 5), incidents: incidents.slice(0, 3) };
    return {
      monitors: monitors
        .filter((m) => m.name.toLowerCase().includes(q) || m.url.toLowerCase().includes(q))
        .slice(0, 5),
      incidents: incidents
        .filter((i) => i.reason.toLowerCase().includes(q) || i.status.toLowerCase().includes(q))
        .slice(0, 3),
    };
  }, [searchQuery, monitors, incidents]);

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-nav px-3 py-5 text-white">
      <div>
        <div className="mb-7 flex items-center gap-2.5 px-3">
          <img
            src="/favicon.png"
            alt="EvidentAPI"
            className="h-7 w-7 rounded-md object-cover"
          />
          <span className="text-lg font-semibold tracking-tight text-white">EvidentAPI</span>
        </div>

        <nav className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setMobileNavOpen(false)}
                className={({ isActive }) =>
                  `flex items-center justify-between rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-teal text-white"
                      : "text-white/70 hover:bg-nav-elevated hover:text-white"
                  }`
                }
              >
                <span className="flex items-center gap-3">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </span>
                {item.badge !== undefined ? (
                  <span className="rounded-full bg-alert-fg px-1.5 py-0.5 font-mono text-[11px] font-semibold leading-none text-white">
                    {item.badge}
                  </span>
                ) : null}
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3">
        <div className="rounded-xl border border-white/10 bg-nav-elevated p-4">
          <div className="mb-2 inline-flex h-7 w-7 items-center justify-center rounded-lg bg-amber-500/15 text-amber-400">
            <span className="text-sm font-bold">⚡</span>
          </div>
          <h3 className="text-sm font-semibold text-white">Upgrade to Pro</h3>
          <p className="mt-1 text-xs leading-relaxed text-white/60">
            Get advanced insights, custom alerts and more.
          </p>
          <button
            type="button"
            onClick={() => {
              setMobileNavOpen(false);
              navigate("/reports");
            }}
            className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-teal px-3 py-2 text-xs font-semibold text-white transition hover:bg-teal/90"
          >
            <span>View Plans</span>
            <span>→</span>
          </button>
        </div>

        <div className="px-2 font-mono text-[11px] text-white/40">EvidentAPI v1.0.0</div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-canvas text-ink">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 lg:block">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileNavOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="animate-fade-in w-64 shrink-0">{sidebarContent}</div>
          <button
            type="button"
            aria-label="Close navigation"
            className="animate-fade-in flex-1 bg-black/40 backdrop-blur-[1px]"
            onClick={() => setMobileNavOpen(false)}
          />
        </div>
      ) : null}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        {demoMode ? (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-warn-fg/20 bg-warn-bg px-4 py-1.5 text-xs text-warn-fg">
            <span>
              <strong>Demo Preview Mode:</strong> Displaying sample telemetry because no live
              authenticated session is active.
            </span>
            <button
              type="button"
              onClick={() => {
                exitDemoMode();
                navigate("/login");
              }}
              className="font-semibold underline hover:no-underline"
            >
              Sign in with live backend
            </button>
          </div>
        ) : null}

        {/* Top Header */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-hairline bg-card px-4 sm:px-6">
          <div className="flex flex-1 items-center gap-3">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMobileNavOpen(true)}
              className="rounded-lg border border-hairline p-2 text-ink-secondary hover:bg-canvas lg:hidden"
            >
              <MenuIcon className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={() => setSearchOpen(true)}
              className="flex w-full max-w-md items-center gap-2.5 rounded-lg border border-hairline bg-canvas/70 px-3 py-2 text-left text-sm text-ink-muted transition hover:border-teal/40"
            >
              <SearchIcon className="h-4 w-4 shrink-0" />
              <span className="truncate">Search monitors, endpoints... (⌘ + K)</span>
            </button>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            {teams.length > 0 ? (
              <select
                aria-label="Active team"
                value={activeTeam?.id ?? ""}
                onChange={(e) => setActiveTeamId(e.target.value)}
                className="hidden rounded-lg border border-hairline bg-card px-2.5 py-1.5 text-xs font-medium text-ink-secondary sm:block"
              >
                {teams.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            ) : null}

            <div className="relative">
              <button
                type="button"
                aria-label="Notifications"
                onClick={() => {
                  setNotifOpen((p) => !p);
                  setProfileOpen(false);
                }}
                className="relative rounded-lg border border-hairline bg-card p-2 text-ink-secondary hover:bg-canvas"
              >
                <BellIcon className="h-4 w-4" />
                {openIncidentCount > 0 ? (
                  <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-alert-fg" />
                ) : null}
              </button>

              {notifOpen ? (
                <div className="animate-dropdown-enter absolute right-0 mt-2 w-80 rounded-xl border border-hairline bg-card p-3 shadow-lg">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold text-ink">Notifications</span>
                    <button
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        navigate("/incidents");
                      }}
                      className="text-xs font-medium text-teal hover:underline"
                    >
                      View all
                    </button>
                  </div>
                  {incidents.length === 0 ? (
                    <p className="py-3 text-xs text-ink-muted">No recent incidents.</p>
                  ) : (
                    <div className="space-y-2">
                      {incidents.slice(0, 4).map((inc) => (
                        <div
                          key={inc.id}
                          className="rounded-lg border border-hairline bg-canvas/50 p-2 text-xs"
                        >
                          <div className="flex items-center justify-between font-medium text-ink">
                            <span className="uppercase">{inc.status}</span>
                            <span className="font-mono text-[10px] text-ink-muted">
                              {new Date(inc.started_at).toLocaleTimeString()}
                            </span>
                          </div>
                          <p className="mt-0.5 truncate text-ink-secondary">{inc.reason}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : null}
            </div>

            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setProfileOpen((p) => !p);
                  setNotifOpen(false);
                }}
                className="flex items-center gap-2 rounded-lg border border-hairline bg-card px-2 py-1.5 text-sm hover:bg-canvas"
              >
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-nav-elevated font-mono text-xs font-semibold text-white">
                  {initials}
                </span>
                <span className="hidden max-w-[140px] truncate font-medium text-ink sm:inline">
                  {displayName}
                </span>
              </button>

              {profileOpen ? (
                <div className="animate-dropdown-enter absolute right-0 mt-2 w-56 rounded-xl border border-hairline bg-card p-2 shadow-lg">
                  <div className="border-b border-hairline px-2.5 py-2">
                    <div className="truncate text-xs font-semibold text-ink">{displayName}</div>
                    <div className="truncate text-[11px] text-ink-muted">{user?.email}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      navigate("/settings");
                    }}
                    className="mt-1 block w-full rounded-lg px-2.5 py-1.5 text-left text-xs text-ink-secondary hover:bg-canvas"
                  >
                    Team & Account Settings
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      void logout().then(() => navigate("/login"));
                    }}
                    className="block w-full rounded-lg px-2.5 py-1.5 text-left text-xs text-alert-fg hover:bg-alert-bg"
                  >
                    {demoMode ? "Exit Demo Mode" : "Sign out"}
                  </button>
                </div>
              ) : null}
            </div>
          </div>
        </header>

        {/* Page Body with subtle route transition */}
        <main key={location.pathname} className="animate-page-enter flex-1 p-4 sm:p-6 lg:p-8">
          {children}
        </main>
      </div>

      {/* Global Search Modal (Cmd/Ctrl + K) */}
      {searchOpen ? (
        <div className="animate-fade-in fixed inset-0 z-50 flex items-start justify-center bg-black/40 p-4 pt-20 backdrop-blur-[1px]">
          <div className="animate-modal-enter w-full max-w-lg rounded-xl border border-hairline bg-card p-4 shadow-xl">
            <div className="flex items-center gap-2 border-b border-hairline pb-3">
              <SearchIcon className="h-4 w-4 text-ink-muted" />
              <input
                autoFocus
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search monitors, endpoints, incidents..."
                className="w-full bg-transparent text-sm text-ink outline-none placeholder:text-ink-muted"
              />
              <button
                type="button"
                onClick={() => setSearchOpen(false)}
                className="rounded border border-hairline px-1.5 py-0.5 font-mono text-[10px] text-ink-muted"
              >
                ESC
              </button>
            </div>
            <div className="mt-3 max-h-72 space-y-3 overflow-y-auto">
              <div>
                <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Monitors ({searchResults.monitors.length})
                </div>
                {searchResults.monitors.length === 0 ? (
                  <p className="text-xs text-ink-muted">No matching monitors.</p>
                ) : (
                  searchResults.monitors.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => {
                        setSearchOpen(false);
                        navigate("/monitors");
                      }}
                      className="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs hover:bg-canvas"
                    >
                      <span className="font-medium text-ink">{m.name}</span>
                      <span className="truncate pl-3 font-mono text-[11px] text-ink-muted">
                        {m.url}
                      </span>
                    </button>
                  ))
                )}
              </div>
              <div>
                <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Incidents ({searchResults.incidents.length})
                </div>
                {searchResults.incidents.length === 0 ? (
                  <p className="text-xs text-ink-muted">No matching incidents.</p>
                ) : (
                  searchResults.incidents.map((inc) => (
                    <button
                      key={inc.id}
                      type="button"
                      onClick={() => {
                        setSearchOpen(false);
                        navigate("/incidents");
                      }}
                      className="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs hover:bg-canvas"
                    >
                      <span className="truncate text-ink">{inc.reason}</span>
                      <span className="font-mono text-[11px] uppercase text-ink-muted">
                        {inc.status}
                      </span>
                    </button>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
