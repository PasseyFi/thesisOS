import {
  Archive,
  BookOpen,
  Bot,
  Briefcase,
  Circle,
  CircleHelp,
  Landmark,
  LogOut,
  MessageSquare,
  Moon,
  Plus,
  Settings,
  Sun,
  Timer,
} from "lucide-react";
import { useEffect, useRef, useState, type MouseEvent as ReactMouseEvent, type ReactNode } from "react";
import { createWorkspace, getMe, getPublicPortfolio, getSettings, getThesis, getWorkspaces } from "./api";
import { signOut } from "./auth";
import { CopilotDrawer } from "./components/CopilotDrawer";
import { SignInModal } from "./components/SignInModal";
import { canonicalPath, parsePath, pathFor, type AppRoute } from "./routes";
import { configureHostedGate, requireHostedSignIn } from "./session";
import type { CopilotContextType, MeResponse, SettingsPublic, Thesis, Workspace } from "./types";
import { btnGhost, btnPrimary, btnSm, field } from "./ui";
import { AddThesisView } from "./views/AddThesisView";
import { AgentsView } from "./views/AgentsView";
import { ClosedLedgerView } from "./views/ClosedLedgerView";
import { HelpView } from "./views/HelpView";
import { PortfolioView } from "./views/PortfolioView";
import { PublicPortfolioView } from "./views/PublicPortfolioView";
import { PublicThesisView } from "./views/PublicThesisView";
import { RoutinesView } from "./views/RoutinesView";
import { SettingsView } from "./views/SettingsView";
import { CioDeskView } from "./views/CioDeskView";
import { WorkspaceChatView } from "./views/WorkspaceChatView";

const THEME_KEY = "thesisos-theme";

const NAV: { route: AppRoute; label: string; icon: typeof BookOpen }[] = [
  { route: { kind: "portfolio" }, label: "Overview", icon: Briefcase },
  { route: { kind: "theses", slug: null }, label: "Theses", icon: BookOpen },
  { route: { kind: "add", tab: "library", slug: null }, label: "Add new thesis", icon: Plus },
  { route: { kind: "routines" }, label: "Routines", icon: Timer },
  { route: { kind: "closed" }, label: "Closed", icon: Archive },
];

const NAV_SECONDARY: { route: AppRoute; label: string; icon: typeof BookOpen }[] = [
  { route: { kind: "agents" }, label: "Agents", icon: Bot },
  { route: { kind: "settings" }, label: "Settings", icon: Settings },
  { route: { kind: "help" }, label: "Help", icon: CircleHelp },
];

function readStoredDark(): boolean {
  try {
    return localStorage.getItem(THEME_KEY) === "dark";
  } catch {
    return false;
  }
}

function pageTitle(route: AppRoute, workspaces: Workspace[]): string {
  if (route.kind === "portfolio") return "Overview";
  if (route.kind === "theses") return route.slug ? "Thesis" : "Theses";
  if (route.kind === "add") return "Add new thesis";
  if (route.kind === "routines") return "Routines";
  if (route.kind === "closed") return "Closed";
  if (route.kind === "settings") return "Settings";
  if (route.kind === "help") return "Help";
  if (route.kind === "agents") return "Agents";
  if (route.kind === "workspace") {
    return workspaces.find((item) => item.slug === route.slug)?.title ?? route.slug;
  }
  return "PasseyFi";
}

function navActive(route: AppRoute, item: AppRoute): boolean {
  if (item.kind === "theses") return route.kind === "theses";
  if (item.kind === "add") return route.kind === "add";
  return route.kind === item.kind;
}

function copilotContextType(route: AppRoute): CopilotContextType {
  if (route.kind === "portfolio") return "portfolio";
  if (route.kind === "theses" && route.slug) return "thesis";
  return "global";
}

function copilotContextLabel(route: AppRoute, thesisTitle: string | null): string {
  if (route.kind === "portfolio") return "Portfolio Book";
  if (route.kind === "theses" && route.slug) return `Thesis: ${thesisTitle || route.slug}`;
  return "Global Research";
}

function sidebarHandle(handle: string): string {
  const value = handle.trim();
  if (!value) return "";
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function isModifiedClick(event: ReactMouseEvent<HTMLAnchorElement>): boolean {
  return event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0;
}

function AppLink({
  to,
  className,
  children,
  onNavigate,
  current,
  role,
}: {
  to: string;
  className?: string;
  children: ReactNode;
  onNavigate: (to: string) => void;
  current?: boolean;
  role?: string;
}) {
  return (
    <a
      href={to}
      className={className}
      role={role}
      aria-current={current ? "page" : undefined}
      onClick={(event) => {
        if (event.defaultPrevented || isModifiedClick(event)) return;
        event.preventDefault();
        onNavigate(to);
      }}
    >
      {children}
    </a>
  );
}

export default function App() {
  const [path, setPath] = useState(() => window.location.pathname);
  const [dark, setDark] = useState(readStoredDark);
  const [settings, setSettings] = useState<SettingsPublic | null>(null);
  const [me, setMe] = useState<MeResponse | null>(null);
  const [signInOpen, setSignInOpen] = useState(false);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [creatingWorkspace, setCreatingWorkspace] = useState(false);
  const [workspaceTitle, setWorkspaceTitle] = useState("");
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);
  const [creatingBusy, setCreatingBusy] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const accountRef = useRef<HTMLDivElement | null>(null);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [copilotDetached, setCopilotDetached] = useState(false);
  const [thesisTitle, setThesisTitle] = useState<string | null>(null);
  const [bookEpoch, setBookEpoch] = useState(0);

  const route = parsePath(path);
  const hostedSignedOut = Boolean(me?.hosted_mode && !me.user);

  function navigate(to: string, replace = false) {
    if (replace) window.history.replaceState({}, "", to);
    else window.history.pushState({}, "", to);
    setPath(to);
  }

  useEffect(() => {
    const redirect = canonicalPath(window.location.pathname);
    if (redirect) navigate(redirect, true);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try {
      localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
    } catch {
      // Ignore private-mode storage failures; the in-memory toggle still works.
    }
  }, [dark]);

  useEffect(() => {
    function onPopState() {
      setPath(window.location.pathname);
    }
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  async function refreshSession() {
    try {
      const payload = await getMe();
      setMe(payload);
      if (payload.hosted_mode && !payload.user) {
        await getPublicPortfolio("showcase").catch(() => undefined);
      }
    } catch {
      setMe(null);
    }
  }

  async function refreshWorkspaces() {
    try {
      const rows = await getWorkspaces();
      setWorkspaces(rows);
    } catch {
      setWorkspaces([]);
    }
  }

  useEffect(() => {
    void refreshSession();
  }, []);

  useEffect(() => {
    configureHostedGate({
      signedOut: hostedSignedOut,
      onSignIn: () => setSignInOpen(true),
      onOpenSettings: () => navigate("/settings"),
    });
  }, [hostedSignedOut]);

  useEffect(() => {
    getSettings()
      .then(setSettings)
      .catch(() => {
        setSettings(null);
      });
  }, [route.kind, me?.user?.user_id]);

  useEffect(() => {
    void refreshWorkspaces();
  }, [me?.user?.user_id, hostedSignedOut]);

  useEffect(() => {
    setCopilotDetached(false);
  }, [path]);

  useEffect(() => {
    if (route.kind !== "theses" || !route.slug) {
      setThesisTitle(null);
      return;
    }
    let cancelled = false;
    getThesis(route.slug)
      .then((thesis) => {
        if (!cancelled) setThesisTitle(thesis.title);
      })
      .catch(() => {
        if (!cancelled) setThesisTitle(route.slug);
      });
    return () => {
      cancelled = true;
    };
  }, [route.kind, route.kind === "theses" ? route.slug : null]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCopilotOpen((open) => !open);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (!accountOpen) return;
    function onPointerDown(event: MouseEvent) {
      if (!accountRef.current?.contains(event.target as Node)) {
        setAccountOpen(false);
      }
    }
    window.addEventListener("mousedown", onPointerDown);
    return () => window.removeEventListener("mousedown", onPointerDown);
  }, [accountOpen]);

  function openThesis(slug: string) {
    navigate(`/theses/${slug}`);
  }

  function startCreateWorkspace() {
    if (!requireHostedSignIn()) return;
    setCreatingWorkspace(true);
    setWorkspaceError(null);
    setWorkspaceTitle("");
  }

  async function submitCreateWorkspace() {
    if (!requireHostedSignIn()) return;
    const title = workspaceTitle.trim();
    if (!title || creatingBusy) return;
    setCreatingBusy(true);
    setWorkspaceError(null);
    try {
      const created = await createWorkspace({ title });
      await refreshWorkspaces();
      setCreatingWorkspace(false);
      setWorkspaceTitle("");
      navigate(`/workspaces/${created.slug}`);
    } catch (err: unknown) {
      setWorkspaceError(err instanceof Error ? err.message : "Could not create workspace");
    } finally {
      setCreatingBusy(false);
    }
  }

  const live = settings?.mode === "live";
  const liveLabel = settings?.live_label ?? "Checking LLM status…";

  if (route.kind === "public-thesis") {
    return (
      <>
        <PublicThesisView
          slug={route.slug}
          onForked={openThesis}
          dark={dark}
          onToggleTheme={() => setDark((value) => !value)}
        />
        <SignInModal
          open={signInOpen}
          onClose={() => setSignInOpen(false)}
          onSignedIn={() => {
            void refreshSession();
          }}
        />
      </>
    );
  }

  if (route.kind === "public-portfolio") {
    return (
      <>
        <PublicPortfolioView
          handle={route.handle}
          onForked={openThesis}
          dark={dark}
          onToggleTheme={() => setDark((value) => !value)}
        />
        <SignInModal
          open={signInOpen}
          onClose={() => setSignInOpen(false)}
          onSignedIn={() => {
            void refreshSession();
          }}
        />
      </>
    );
  }

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-paper text-ink">
      {hostedSignedOut ? (
        <div className="mx-2 mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-surface px-4 py-2 text-sm shadow-card ring-1 ring-ink/10">
          <p>Viewing Public Showcase Fund · Sign in to fork theses & get 10 free AI runs.</p>
          <button
            type="button"
            className={btnPrimary}
            onClick={() => setSignInOpen(true)}
          >
            Sign in
          </button>
        </div>
      ) : null}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <aside className={`flex h-full shrink-0 flex-col overflow-hidden bg-paper ${copilotOpen ? "w-[12.8rem]" : "w-64"}`}>
          <div className="px-3 py-3">
            <AppLink
              to="/portfolio"
              className="flex items-center gap-2 rounded-lg px-2 py-1.5 no-underline hover:bg-hover"
              onNavigate={navigate}
              current={route.kind === "portfolio"}
            >
              <div className="flex size-8 items-center justify-center rounded-lg bg-slate text-paper">
                <Landmark size={16} />
              </div>
              <div className="min-w-0">
                <h1 className="truncate text-[13px] font-medium text-muted">PasseyFi</h1>
                <p className="truncate text-[11px] text-muted/80">
                  {me?.hosted_mode ? (hostedSignedOut ? "Public showcase" : "Hosted IC workspace") : "Local IC workspace"}
                </p>
              </div>
            </AppLink>
          </div>
          <nav className="flex flex-1 flex-col gap-0.5 overflow-y-auto px-3 py-1">
            <p className="px-2 pb-1 pt-2 text-[11px] font-medium text-muted">Portfolio</p>
            {NAV.map((item) => {
              const Icon = item.icon;
              const active = navActive(route, item.route);
              return (
                <AppLink
                  key={item.label}
                  to={pathFor(item.route)}
                  className={`flex h-7 min-w-0 items-center gap-2 rounded-md px-2 text-left text-[13px] no-underline ${
                    active ? "bg-hover font-medium text-muted" : "text-muted hover:bg-hover"
                  }`}
                  onNavigate={navigate}
                  current={active}
                >
                  <Icon size={14} className="shrink-0" />
                  <span className="truncate">{item.label}</span>
                </AppLink>
              );
            })}
            <div className="mt-3 flex items-center justify-between px-2 pb-1 pt-2">
              <p className="text-[11px] font-medium text-muted">Chat threads</p>
              <button
                type="button"
                className="rounded-md p-1 text-muted hover:bg-hover hover:text-ink"
                aria-label="Create chat thread"
                title="Create chat thread"
                onClick={startCreateWorkspace}
              >
                <Plus size={14} />
              </button>
            </div>
            {creatingWorkspace ? (
              <form
                className="px-2 pb-1"
                onSubmit={(event) => {
                  event.preventDefault();
                  void submitCreateWorkspace();
                }}
              >
                <input
                  className={`${field} h-8`}
                  value={workspaceTitle}
                  onChange={(event) => setWorkspaceTitle(event.target.value)}
                  placeholder="Thread name"
                  autoFocus
                  maxLength={80}
                />
                <div className="mt-1 flex gap-1">
                  <button
                    type="submit"
                    className={`${btnPrimary} ${btnSm}`}
                    disabled={creatingBusy || !workspaceTitle.trim()}
                  >
                    Create
                  </button>
                  <button
                    type="button"
                    className={`${btnGhost} ${btnSm} text-muted`}
                    onClick={() => {
                      setCreatingWorkspace(false);
                      setWorkspaceError(null);
                    }}
                  >
                    Cancel
                  </button>
                </div>
                {workspaceError ? <p className="mt-1 text-xs text-crimson">{workspaceError}</p> : null}
              </form>
            ) : null}
            {workspaces.map((workspace) => {
              const active = route.kind === "workspace" && route.slug === workspace.slug;
              return (
                <AppLink
                  key={workspace.slug}
                  to={`/workspaces/${workspace.slug}`}
                  className={`flex h-7 items-center gap-2 rounded-md px-2 text-left text-[13px] no-underline ${
                    active ? "bg-hover font-medium text-muted" : "text-muted hover:bg-hover"
                  }`}
                  onNavigate={navigate}
                  current={active}
                >
                  <MessageSquare size={14} />
                  <span className="truncate">{workspace.title}</span>
                </AppLink>
              );
            })}
            <p className="px-2 pb-1 pt-3 text-[11px] font-medium text-muted">Misc</p>
            {NAV_SECONDARY.map((item) => {
              const Icon = item.icon;
              const active = navActive(route, item.route);
              return (
                <AppLink
                  key={item.label}
                  to={pathFor(item.route)}
                  className={`flex h-7 min-w-0 items-center gap-2 rounded-md px-2 text-left text-[13px] no-underline ${
                    active ? "bg-hover font-medium text-muted" : "text-muted hover:bg-hover"
                  }`}
                  onNavigate={navigate}
                  current={active}
                >
                  <Icon size={14} className="shrink-0" />
                  <span className="truncate">{item.label}</span>
                </AppLink>
              );
            })}
          </nav>
          <div className="flex items-center justify-between px-3 py-3">
            <div className="relative min-w-0" ref={accountRef}>
              {me?.hosted_mode && me.user ? (
                <>
                  <button
                    type="button"
                    className={`truncate rounded-md px-2 py-1 text-left text-[13px] text-muted hover:bg-hover hover:text-ink ${
                      copilotOpen ? "max-w-[5.5rem]" : "max-w-[9.5rem]"
                    }`}
                    aria-haspopup="menu"
                    aria-expanded={accountOpen}
                    onClick={() => setAccountOpen((open) => !open)}
                  >
                    {sidebarHandle(me.user.handle)}
                  </button>
                  {accountOpen ? (
                    <div
                      role="menu"
                      className="absolute bottom-full left-0 z-20 mb-1 w-40 rounded-md border border-line bg-surface py-1 shadow-card"
                    >
                      <AppLink
                        to="/settings"
                        role="menuitem"
                        className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-[13px] text-muted no-underline hover:bg-hover hover:text-ink"
                        onNavigate={(to) => {
                          setAccountOpen(false);
                          navigate(to);
                        }}
                      >
                        <Settings size={14} />
                        Settings
                      </AppLink>
                      <button
                        type="button"
                        role="menuitem"
                        className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-[13px] text-crimson hover:bg-hover"
                        onClick={() => {
                          setAccountOpen(false);
                          void signOut().then(() => refreshSession());
                        }}
                      >
                        <LogOut size={14} />
                        Log out
                      </button>
                    </div>
                  ) : null}
                </>
              ) : hostedSignedOut ? (
                <button
                  type="button"
                  className="rounded-md px-2 py-1 text-[13px] text-muted hover:bg-hover hover:text-ink"
                  onClick={() => setSignInOpen(true)}
                >
                  Sign in
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    className="rounded-md px-2 py-1 text-left text-[13px] text-muted hover:bg-hover hover:text-ink"
                    aria-haspopup="menu"
                    aria-expanded={accountOpen}
                    onClick={() => setAccountOpen((open) => !open)}
                  >
                    Local
                  </button>
                  {accountOpen ? (
                    <div
                      role="menu"
                      className="absolute bottom-full left-0 z-20 mb-1 w-40 rounded-md border border-line bg-surface py-1 shadow-card"
                    >
                      <AppLink
                        to="/settings"
                        role="menuitem"
                        className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-[13px] text-muted no-underline hover:bg-hover hover:text-ink"
                        onNavigate={(to) => {
                          setAccountOpen(false);
                          navigate(to);
                        }}
                      >
                        <Settings size={14} />
                        Settings
                      </AppLink>
                    </div>
                  ) : null}
                </>
              )}
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                className="rounded-md p-1.5 text-muted hover:bg-hover hover:text-ink"
                aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
                title={dark ? "Light theme" : "Dark theme"}
                onClick={() => setDark((value) => !value)}
              >
                {dark ? <Sun size={14} /> : <Moon size={14} />}
              </button>
              <button
                type="button"
                className={`rounded-md p-1.5 ${live ? "text-forest" : "text-amber"}`}
                aria-label={liveLabel}
                title={liveLabel}
                onClick={() => {
                  if (!live) navigate("/settings");
                }}
              >
                <Circle size={10} fill="currentColor" />
              </button>
            </div>
          </div>
        </aside>
        <CopilotDrawer
          open={copilotOpen}
          contextType={copilotContextType(route)}
          contextId={route.kind === "theses" ? route.slug : null}
          contextLabel={copilotContextLabel(route, thesisTitle)}
          detached={copilotDetached}
          onDetach={() => setCopilotDetached(true)}
          onClose={() => setCopilotOpen(false)}
          onApplied={(thesis: Thesis, kind) => {
            if (kind === "create_thesis" || kind === "update_thesis" || kind === "save_research_note") {
              setBookEpoch((value) => value + 1);
              navigate(`/theses/${thesis.slug}`);
            }
          }}
        />
        <main className="m-2 ml-0 flex min-h-0 min-w-0 flex-1 overflow-hidden rounded-xl bg-surface shadow-card">
          <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
            <header className="flex h-14 shrink-0 items-center justify-between border-b border-line px-4">
              <p className="text-sm font-medium">{pageTitle(route, workspaces)}</p>
              <button
                type="button"
                className={`${btnGhost} ${btnSm}`}
                onClick={() => setCopilotOpen((open) => !open)}
              >
                Copilot
                <span className="mono text-xs text-muted">Ctrl+K</span>
              </button>
            </header>
            <div className={`min-h-0 flex-1 ${route.kind === "workspace" ? "overflow-hidden" : "overflow-auto"}`}>
              {route.kind === "portfolio" ? (
                <PortfolioView
                  canMutate={!hostedSignedOut}
                  onOpenThesis={openThesis}
                  onGoToTheses={() => navigate("/theses")}
                  onAddThesis={() => navigate("/add/library")}
                />
              ) : null}
              {route.kind === "theses" ? (
                <CioDeskView
                  key={bookEpoch}
                  canMutate={!hostedSignedOut}
                  focusSlug={route.slug}
                  onSelectSlug={(slug) => navigate(`/theses/${slug}`)}
                  onBack={() => navigate("/theses")}
                  onAddThesis={() => navigate("/add/library")}
                  onOpenCopilot={() => setCopilotOpen(true)}
                />
              ) : null}
              {route.kind === "add" ? (
                <AddThesisView
                  tab={route.tab}
                  librarySlug={route.slug}
                  onTabChange={(tab) =>
                    navigate(
                      tab === "ingest"
                        ? "/add/ingest"
                        : tab === "aggregate"
                          ? "/add/aggregate"
                          : tab === "write"
                            ? "/add/write"
                            : "/add/library",
                    )
                  }
                  onOpenThesis={openThesis}
                  onOpenPublicThesis={(slug) => navigate(`/add/library/${slug}`)}
                  onBackToLibrary={() => navigate("/add/library")}
                />
              ) : null}
              {route.kind === "routines" ? <RoutinesView /> : null}
              {route.kind === "closed" ? <ClosedLedgerView /> : null}
              {route.kind === "settings" ? (
                <SettingsView onSaved={setSettings} me={me} onProfileSaved={() => void refreshSession()} />
              ) : null}
              {route.kind === "help" ? (
                <HelpView
                  onGoToLibrary={() => navigate("/add/library")}
                  onGoToIngest={() => navigate("/add/ingest")}
                  onGoToTheses={() => navigate("/theses")}
                  onGoToPortfolio={() => navigate("/portfolio")}
                />
              ) : null}
              {route.kind === "agents" ? <AgentsView /> : null}
              {route.kind === "workspace" ? <WorkspaceChatView slug={route.slug} /> : null}
            </div>
          </div>
        </main>
      </div>
      <SignInModal
        open={signInOpen}
        onClose={() => setSignInOpen(false)}
        onSignedIn={() => {
          void refreshSession();
        }}
      />
    </div>
  );
}
