import {
  Archive,
  BookOpen,
  Briefcase,
  Circle,
  Moon,
  Plus,
  Settings,
  Sun,
  Timer,
} from "lucide-react";
import { useEffect, useState } from "react";
import { getMe, getPublicPortfolio, getSettings } from "./api";
import { signOut } from "./auth";
import { SignInModal } from "./components/SignInModal";
import { canonicalPath, parsePath, pathFor, type AppRoute } from "./routes";
import { configureHostedGate } from "./session";
import type { MeResponse, SettingsPublic } from "./types";
import { AddThesisView } from "./views/AddThesisView";
import { ClosedLedgerView } from "./views/ClosedLedgerView";
import { PortfolioView } from "./views/PortfolioView";
import { PublicPortfolioView } from "./views/PublicPortfolioView";
import { PublicThesisView } from "./views/PublicThesisView";
import { RoutinesView } from "./views/RoutinesView";
import { SettingsView } from "./views/SettingsView";
import { CioDeskView } from "./views/CioDeskView";

const THEME_KEY = "thesisos-theme";

const NAV: { route: AppRoute; label: string; icon: typeof BookOpen }[] = [
  { route: { kind: "portfolio" }, label: "Portfolio", icon: Briefcase },
  { route: { kind: "theses", slug: null }, label: "Theses", icon: BookOpen },
  { route: { kind: "add", tab: "library" }, label: "Add new thesis", icon: Plus },
  { route: { kind: "routines" }, label: "Routines", icon: Timer },
  { route: { kind: "closed" }, label: "Closed", icon: Archive },
  { route: { kind: "settings" }, label: "Settings", icon: Settings },
];

function readStoredDark(): boolean {
  try {
    return localStorage.getItem(THEME_KEY) !== "light";
  } catch {
    return true;
  }
}

function navActive(route: AppRoute, item: AppRoute): boolean {
  if (item.kind === "theses") return route.kind === "theses";
  if (item.kind === "add") return route.kind === "add";
  return route.kind === item.kind;
}

export default function App() {
  const [path, setPath] = useState(() => window.location.pathname);
  const [dark, setDark] = useState(readStoredDark);
  const [settings, setSettings] = useState<SettingsPublic | null>(null);
  const [me, setMe] = useState<MeResponse | null>(null);
  const [signInOpen, setSignInOpen] = useState(false);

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

  function openThesis(slug: string) {
    navigate(`/theses/${slug}`);
  }

  const live = settings?.mode === "live";
  const liveLabel = settings?.live_label ?? "Checking LLM status…";

  if (route.kind === "public-thesis") {
    return (
      <>
        <PublicThesisView slug={route.slug} onForked={openThesis} />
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
        <PublicPortfolioView handle={route.handle} onForked={openThesis} />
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
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-surface px-4 py-2 text-sm">
          <p>Viewing Public Showcase Fund · Sign in to fork theses & get 10 free AI runs.</p>
          <button
            type="button"
            className="border border-slate bg-slate px-3 py-1 text-sm text-paper"
            onClick={() => setSignInOpen(true)}
          >
            Sign in
          </button>
        </div>
      ) : null}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <aside className="flex h-full w-56 shrink-0 flex-col border-r border-line bg-surface">
          <div className="border-b border-line px-3 py-3">
            <p className="text-[10px] uppercase tracking-[0.18em] text-muted">
              {me?.hosted_mode ? (hostedSignedOut ? "Public showcase" : "Hosted IC workspace") : "Local IC workspace"}
            </p>
            <h1 className="serif mt-1 text-2xl">ThesisOS</h1>
          </div>
          <nav className="flex flex-1 flex-col gap-0.5 overflow-y-auto p-2">
            {NAV.map((item) => {
              const Icon = item.icon;
              const active = navActive(route, item.route);
              return (
                <button
                  key={item.label}
                  type="button"
                  className={`flex items-center gap-2 border-l-2 px-2.5 py-1.5 text-left text-sm ${
                    active
                      ? "border-slate bg-hover text-ink"
                      : "border-transparent text-muted hover:bg-hover hover:text-ink"
                  }`}
                  onClick={() => navigate(pathFor(item.route))}
                >
                  <Icon size={15} />
                  {item.label}
                </button>
              );
            })}
          </nav>
          <div className="flex items-center justify-between border-t border-line px-3 py-2">
            <button
              type="button"
              className="border border-line p-1.5 text-muted hover:bg-hover"
              aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
              title={dark ? "Light theme" : "Dark theme"}
              onClick={() => setDark((value) => !value)}
            >
              {dark ? <Sun size={14} /> : <Moon size={14} />}
            </button>
            <div className="flex items-center gap-1">
              {me?.hosted_mode && me.user ? (
                <button
                  type="button"
                  className="border border-line px-2 py-1 text-[11px] text-muted hover:bg-hover"
                  onClick={() => {
                    void signOut().then(() => refreshSession());
                  }}
                >
                  Sign out
                </button>
              ) : null}
              <button
                type="button"
                className={`border p-1.5 ${live ? "border-forest text-forest" : "border-amber text-amber"}`}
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
        <main className="min-h-0 min-w-0 flex-1 overflow-auto">
          {route.kind === "portfolio" ? (
            <PortfolioView
              onOpenThesis={openThesis}
              onGoToTheses={() => navigate("/theses")}
              onAddThesis={() => navigate("/add/library")}
            />
          ) : null}
          {route.kind === "theses" ? (
            <CioDeskView
              focusSlug={route.slug}
              onSelectSlug={(slug) => navigate(`/theses/${slug}`)}
              onAddThesis={() => navigate("/add/library")}
            />
          ) : null}
          {route.kind === "add" ? (
            <AddThesisView
              tab={route.tab}
              onTabChange={(tab) => navigate(tab === "ingest" ? "/add/ingest" : "/add/library")}
              onOpenThesis={openThesis}
              onOpenPublicThesis={(slug) => navigate(`/t/${slug}`)}
            />
          ) : null}
          {route.kind === "routines" ? <RoutinesView /> : null}
          {route.kind === "closed" ? <ClosedLedgerView /> : null}
          {route.kind === "settings" ? (
            <SettingsView onSaved={setSettings} me={me} onProfileSaved={() => void refreshSession()} />
          ) : null}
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
