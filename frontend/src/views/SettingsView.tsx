import { useEffect, useState } from "react";
import { getSettings, patchMe, saveSettings, testSettings } from "../api";
import { getStoredRecord, updateAccountEmail, updateAccountPassword } from "../auth";
import type { LLMProvider, McpServerConfig, MeResponse, SearchProvider, SettingsPublic } from "../types";
import { btnDanger, btnOutline, btnSm, field } from "../ui";

const PROVIDERS: { id: LLMProvider; label: string }[] = [
  { id: "openrouter", label: "OpenRouter" },
  { id: "openai", label: "OpenAI" },
  { id: "anthropic", label: "Anthropic" },
  { id: "gemini", label: "Google Gemini" },
  { id: "ollama", label: "Ollama / Custom OpenAI-compatible" },
];

const SEARCH_PROVIDERS: { id: SearchProvider; label: string }[] = [
  { id: "duckduckgo", label: "DuckDuckGo (no key)" },
  { id: "tavily", label: "Tavily" },
  { id: "brave", label: "Brave Search" },
];

const MODEL_PRESETS: Record<LLMProvider, string[]> = {
  openrouter: [
    "openrouter/anthropic/claude-sonnet-4",
    "openrouter/google/gemini-2.5-pro",
    "openrouter/openai/gpt-4.1-mini",
  ],
  openai: ["gpt-4.1-mini", "gpt-4.1", "gpt-4o"],
  anthropic: ["claude-sonnet-4-5", "claude-opus-4-5"],
  gemini: ["gemini/gemini-2.5-pro", "gemini/gemini-2.5-flash"],
  ollama: ["ollama/llama3.1", "ollama/qwen2.5"],
};

interface SettingsViewProps {
  onSaved: (settings: SettingsPublic) => void;
  me?: MeResponse | null;
  onProfileSaved?: () => void;
}

export function SettingsView({ onSaved, me = null, onProfileSaved }: SettingsViewProps) {
  const [provider, setProvider] = useState<LLMProvider>("openrouter");
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState(MODEL_PRESETS.openrouter[0]);
  const [customModel, setCustomModel] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [masked, setMasked] = useState("");
  const [searchProvider, setSearchProvider] = useState<SearchProvider>("duckduckgo");
  const [searchKey, setSearchKey] = useState("");
  const [searchMasked, setSearchMasked] = useState("");
  const [mcpServers, setMcpServers] = useState<McpServerConfig[]>([]);
  const [mcpOpen, setMcpOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [handle, setHandle] = useState(me?.user?.handle ?? "");
  const [portfolioPublic, setPortfolioPublic] = useState(Boolean(me?.user?.portfolio_public));
  const [copiedShare, setCopiedShare] = useState(false);
  const [section, setSection] = useState<"profile" | "llm">(me?.hosted_mode ? "profile" : "llm");
  const [email, setEmail] = useState(me?.email || getStoredRecord()?.email || "");
  const [emailPassword, setEmailPassword] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [nextPassword, setNextPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  useEffect(() => {
    setHandle(me?.user?.handle ?? "");
    setPortfolioPublic(Boolean(me?.user?.portfolio_public));
    setEmail(me?.email || getStoredRecord()?.email || "");
  }, [me?.user?.handle, me?.user?.portfolio_public, me?.email]);

  useEffect(() => {
    getSettings()
      .then((settings) => {
        setProvider(settings.provider);
        setModel(settings.model);
        setCustomModel(settings.model);
        setBaseUrl(settings.base_url);
        setMasked(settings.api_key_masked);
        setApiKey(settings.api_key_masked);
        setSearchProvider(settings.search_provider);
        setSearchMasked(settings.search_api_key_masked);
        setSearchKey(settings.search_api_key_masked);
        setMcpServers(settings.mcp_servers);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load settings");
      });
  }, []);

  function applyProvider(next: LLMProvider) {
    setProvider(next);
    const preset = MODEL_PRESETS[next][0];
    setModel(preset);
    setCustomModel(preset);
    if (next === "ollama" && !baseUrl) {
      setBaseUrl("http://127.0.0.1:11434");
    }
  }

  async function save() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await saveSettings({
        provider,
        api_key: apiKey.trim() === masked ? null : apiKey,
        model: (customModel || model).trim(),
        base_url: baseUrl.trim(),
        search_provider: searchProvider,
        search_api_key: searchKey.trim() === searchMasked ? null : searchKey,
        mcp_servers: mcpServers,
      });
      setMasked(saved.api_key_masked);
      setApiKey(saved.api_key_masked);
      setSearchMasked(saved.search_api_key_masked);
      setSearchKey(saved.search_api_key_masked);
      setMcpServers(saved.mcp_servers);
      setNotice(saved.mode === "live" ? `Saved. ${saved.live_label}` : "Saved. Still in Demo Mode.");
      onSaved(saved);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setBusy(false);
    }
  }

  async function testConnection() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await testSettings();
      if (result.ok) {
        setNotice(`Connection ok · ${result.model} · ${result.latency_ms} ms`);
      } else {
        setError(result.error ?? "Connection failed");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Test failed");
    } finally {
      setBusy(false);
    }
  }

  const presets = MODEL_PRESETS[provider];
  const remaining = me ? Math.max(0, me.free_runs_limit - me.free_runs_used) : 0;
  const sharePath = handle ? `/p/${handle}` : "";

  async function saveProfile() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await patchMe({ handle: handle.trim().toLowerCase(), portfolio_public: portfolioPublic });
      setHandle(saved.handle);
      setNotice("Sharing settings saved.");
      onProfileSaved?.();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Profile save failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveEmail() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await updateAccountEmail(email, emailPassword);
      setEmailPassword("");
      setNotice("Email updated.");
      onProfileSaved?.();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Email update failed");
    } finally {
      setBusy(false);
    }
  }

  async function savePassword() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      if (nextPassword !== confirmPassword) {
        throw new Error("New password and confirmation do not match.");
      }
      const accountEmail = email.trim() || me?.email || getStoredRecord()?.email || "";
      if (!accountEmail) {
        throw new Error("Account email is missing. Sign in again and retry.");
      }
      await updateAccountPassword(currentPassword, nextPassword, accountEmail);
      setCurrentPassword("");
      setNextPassword("");
      setConfirmPassword("");
      setNotice("Password updated.");
      onProfileSaved?.();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Password update failed");
    } finally {
      setBusy(false);
    }
  }

  async function copyShareLink() {
    if (!sharePath) return;
    try {
      await navigator.clipboard.writeText(`${window.location.origin}${sharePath}`);
      setCopiedShare(true);
      window.setTimeout(() => setCopiedShare(false), 1600);
    } catch {
      setError("Could not copy the public portfolio link.");
    }
  }

  return (
    <div className="flex min-h-full">
      <nav className="w-52 shrink-0 border-r border-line px-3 py-4" aria-label="Settings sections">
        <p className="px-2 pb-2 text-[11px] font-medium text-muted">Settings</p>
        <button
          type="button"
          className={`flex h-8 w-full items-center rounded-md px-2 text-left text-[13px] ${
            section === "profile" ? "bg-hover font-medium text-ink" : "text-muted hover:bg-hover"
          }`}
          onClick={() => setSection("profile")}
        >
          Profile & sharing
        </button>
        <button
          type="button"
          className={`mt-0.5 flex h-8 w-full items-center rounded-md px-2 text-left text-[13px] ${
            section === "llm" ? "bg-hover font-medium text-ink" : "text-muted hover:bg-hover"
          }`}
          onClick={() => setSection("llm")}
        >
          LLM
        </button>
      </nav>
      <div className="min-w-0 flex-1 px-6 py-6">
      {section === "profile" ? (
        <>
          <h2 className="text-2xl font-semibold tracking-tight">Profile & sharing</h2>
          <p className="mt-1 text-sm text-muted">
            Your public handle and whether other people can open the book.
          </p>
          {me?.hosted_mode && me.user ? (
            <div className="mt-6 space-y-4 border border-line bg-surface p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-lg">Public profile</h3>
                <span className="mono border border-line px-2 py-0.5 text-xs text-muted">
                  {remaining} free starter runs left
                </span>
              </div>
              <div className="h-1.5 w-full border border-line bg-paper">
                <div
                  className="h-full bg-slate"
                  style={{ width: `${Math.min(100, ((me.free_runs_used || 0) / Math.max(1, me.free_runs_limit || 10)) * 100)}%` }}
                />
              </div>
              <label className="block text-sm">
                Handle
                <input
                  className={`mono mt-1 ${field}`}
                  value={handle}
                  autoComplete="off"
                  onChange={(event) => setHandle(event.target.value.toLowerCase())}
                />
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={portfolioPublic}
                  onChange={(event) => setPortfolioPublic(event.target.checked)}
                />
                Make Portfolio Public
              </label>
              {sharePath ? (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="mono text-sm">{sharePath}</span>
                  <button type="button" className={`${btnOutline} ${btnSm}`} onClick={() => void copyShareLink()}>
                    {copiedShare ? "Copied" : "Copy link"}
                  </button>
                </div>
              ) : null}
              <button
                type="button"
                className={btnOutline}
                disabled={busy}
                onClick={() => {
                  void saveProfile();
                }}
              >
                Save sharing
              </button>
            </div>
          ) : null}
          {me?.hosted_mode && me.user ? (
            <>
              <form
                className="mt-4 space-y-4 border border-line bg-surface p-4"
                onSubmit={(event) => {
                  event.preventDefault();
                  void saveEmail();
                }}
              >
                <h3 className="text-lg">Email</h3>
                <label className="block text-sm">
                  Email
                  <input
                    className={`mt-1 ${field}`}
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                  />
                </label>
                <label className="block text-sm">
                  Current password
                  <input
                    className={`mt-1 ${field}`}
                    type="password"
                    autoComplete="current-password"
                    value={emailPassword}
                    onChange={(event) => setEmailPassword(event.target.value)}
                  />
                </label>
                <button type="submit" className={btnOutline} disabled={busy}>
                  Update email
                </button>
              </form>
              <form
                className="mt-4 space-y-4 border border-line bg-surface p-4"
                onSubmit={(event) => {
                  event.preventDefault();
                  void savePassword();
                }}
              >
                <h3 className="text-lg">Password</h3>
                <label className="block text-sm">
                  Current password
                  <input
                    className={`mt-1 ${field}`}
                    type="password"
                    autoComplete="current-password"
                    value={currentPassword}
                    onChange={(event) => setCurrentPassword(event.target.value)}
                  />
                </label>
                <label className="block text-sm">
                  New password
                  <input
                    className={`mt-1 ${field}`}
                    type="password"
                    autoComplete="new-password"
                    value={nextPassword}
                    onChange={(event) => setNextPassword(event.target.value)}
                  />
                </label>
                <label className="block text-sm">
                  Confirm new password
                  <input
                    className={`mt-1 ${field}`}
                    type="password"
                    autoComplete="new-password"
                    value={confirmPassword}
                    onChange={(event) => setConfirmPassword(event.target.value)}
                  />
                </label>
                <button type="submit" className={btnOutline} disabled={busy}>
                  Change password
                </button>
              </form>
            </>
          ) : null}
          {me?.hosted_mode && me.user ? null : (
            <p className="mt-6 text-sm text-muted">
              {me?.hosted_mode
                ? "Sign in to set a public handle and share the portfolio."
                : "Local mode keeps the book on this machine. Hosted sharing is available after sign-in."}
            </p>
          )}
        </>
      ) : (
        <>
          <h2 className="text-2xl font-semibold tracking-tight">LLM</h2>
          <p className="mt-1 text-sm text-muted">
            Plug in your own provider key. Saving a key switches ThesisOS from Demo Mode to Live LLM Mode.
          </p>
      <form
        className="mt-6 space-y-4 border border-line bg-surface p-4"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <label className="block text-sm">
          Provider
          <select
            className={`mt-1 ${field}`}
            value={provider}
            onChange={(event) => applyProvider(event.target.value as LLMProvider)}
          >
            {PROVIDERS.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </select>
        </label>

        <label className="block text-sm">
          API key
          <input
            type="text"
            name="llm-api-key"
            autoComplete="off"
            autoCorrect="off"
            autoCapitalize="off"
            spellCheck={false}
            data-1p-ignore="true"
            data-lpignore="true"
            className={`mono mt-1 ${field}`}
            value={apiKey}
            placeholder={provider === "ollama" ? "Optional for local Ollama" : "Paste provider API key"}
            onChange={(event) => setApiKey(event.target.value)}
          />
        </label>

        <label className="block text-sm">
          Model preset
          <select
            className={`mono mt-1 ${field}`}
            value={presets.includes(model) ? model : ""}
            onChange={(event) => {
              setModel(event.target.value);
              setCustomModel(event.target.value);
            }}
          >
            <option value="">Custom model</option>
            {presets.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>

        <label className="block text-sm">
          Custom model
          <input
            className={`mono mt-1 ${field}`}
            value={customModel}
            onChange={(event) => {
              setCustomModel(event.target.value);
              setModel(event.target.value);
            }}
          />
        </label>

        <label className="block text-sm">
          Base URL
          <input
            className={`mono mt-1 ${field}`}
            value={baseUrl}
            placeholder={provider === "ollama" ? "http://127.0.0.1:11434" : "Optional override"}
            onChange={(event) => setBaseUrl(event.target.value)}
          />
        </label>

        <label className="block text-sm">
          Search provider
          <select
            className={`mt-1 ${field}`}
            value={searchProvider}
            onChange={(event) => setSearchProvider(event.target.value as SearchProvider)}
          >
            {SEARCH_PROVIDERS.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </select>
        </label>

        <label className="block text-sm">
          Search API key
          <input
            type="text"
            name="search-api-key"
            autoComplete="off"
            autoCorrect="off"
            autoCapitalize="off"
            spellCheck={false}
            data-1p-ignore="true"
            data-lpignore="true"
            className={`mono mt-1 ${field}`}
            value={searchKey}
            placeholder={searchProvider === "duckduckgo" ? "Not required for DuckDuckGo" : "Paste search API key"}
            onChange={(event) => setSearchKey(event.target.value)}
          />
        </label>

        <div className="border border-line">
          <button
            type="button"
            className="flex w-full items-center justify-between px-3 py-2 text-left text-sm"
            onClick={() => setMcpOpen((open) => !open)}
          >
            <span>External MCP Servers</span>
            <span className="text-xs text-muted">{mcpOpen ? "Hide" : "Show"}</span>
          </button>
          {mcpOpen ? (
            <div className="space-y-3 border-t border-line p-3">
              {mcpServers.map((server, index) => (
                <div key={`${server.name}-${index}`} className="grid gap-2 border border-line p-2">
                  <input
                    className={field}
                    value={server.name}
                    placeholder="Name"
                    onChange={(event) =>
                      setMcpServers((rows) =>
                        rows.map((item, itemIndex) =>
                          itemIndex === index ? { ...item, name: event.target.value } : item,
                        ),
                      )
                    }
                  />
                  <input
                    className={`mono ${field}`}
                    value={server.url_or_command}
                    placeholder="https://… or command"
                    onChange={(event) =>
                      setMcpServers((rows) =>
                        rows.map((item, itemIndex) =>
                          itemIndex === index ? { ...item, url_or_command: event.target.value } : item,
                        ),
                      )
                    }
                  />
                  <label className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={server.enabled}
                      onChange={(event) =>
                        setMcpServers((rows) =>
                          rows.map((item, itemIndex) =>
                            itemIndex === index ? { ...item, enabled: event.target.checked } : item,
                          ),
                        )
                      }
                    />
                    Enabled
                  </label>
                  <button
                    type="button"
                    className={`${btnDanger} ${btnSm} justify-self-start`}
                    onClick={() => setMcpServers((rows) => rows.filter((_, itemIndex) => itemIndex !== index))}
                  >
                    Remove
                  </button>
                </div>
              ))}
              <button
                type="button"
                className={`${btnOutline} ${btnSm}`}
                onClick={() =>
                  setMcpServers((rows) => [...rows, { name: "", url_or_command: "", enabled: false }])
                }
              >
                Add MCP server
              </button>
            </div>
          ) : null}
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="submit" className={btnOutline} disabled={busy}>
            Save
          </button>
          <button
            type="button"
            className={btnOutline}
            disabled={busy}
            onClick={() => {
              void testConnection();
            }}
          >
            Test Connection
          </button>
        </div>
      </form>
        </>
      )}

      {error ? <p className="mt-3 text-sm text-crimson">{error}</p> : null}
      {notice ? <p className="mt-3 text-sm text-forest">{notice}</p> : null}
      </div>
    </div>
  );
}
