import { KeyRound, User } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { getSettings, patchMe, saveSettings, testSettings } from "../api";
import { getStoredRecord, updateAccountEmail, updateAccountPassword } from "../auth";
import { AlertBanner } from "../components/AlertBanner";
import type { LLMProvider, McpServerConfig, MeResponse, SearchProvider, SettingsPublic } from "../types";
import { btnDanger, btnOutline, btnPrimary, btnSm, field, pageLead, pageTitle } from "../ui";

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

function SettingsCard({
  title,
  description,
  children,
  footer,
}: {
  title: string;
  description: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <section className="overflow-hidden rounded-xl border border-line bg-surface">
      <div className="px-5 py-4">
        <h3 className="text-base font-semibold tracking-tight">{title}</h3>
        <p className="mt-1 text-sm text-muted">{description}</p>
      </div>
      <div className="border-t border-line">{children}</div>
      {footer}
    </section>
  );
}

function SettingsRow({
  label,
  hint,
  children,
}: {
  label: string;
  hint: string;
  children: ReactNode;
}) {
  return (
    <div className="grid gap-3 border-t border-line px-5 py-4 first:border-t-0 md:grid-cols-[minmax(0,16rem)_minmax(0,1fr)] md:items-start">
      <div>
        <p className="text-sm font-medium">{label}</p>
        <p className="mt-1 text-sm text-muted">{hint}</p>
      </div>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

function SettingsFooter({ hint, children }: { hint: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-hover/40 px-5 py-3">
      <p className="text-sm text-muted">{hint}</p>
      <div className="flex flex-wrap gap-2">{children}</div>
    </div>
  );
}

function Switch({
  checked,
  onChange,
  label,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      className={`relative h-5 w-9 rounded-full transition-colors ${checked ? "bg-slate" : "bg-line"}`}
      onClick={() => onChange(!checked)}
    >
      <span
        className={`absolute top-0.5 h-4 w-4 rounded-full bg-surface shadow-xs transition-[left] ${
          checked ? "left-4" : "left-0.5"
        }`}
      />
    </button>
  );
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
    <div className="px-6 py-6">
      <h2 className={pageTitle}>Settings</h2>
      <p className={pageLead}>Manage your profile, sharing, and model connection.</p>

      <nav className="mt-5 flex flex-wrap gap-1 border-b border-line" aria-label="Settings sections">
        <button
          type="button"
          className={`inline-flex h-9 items-center gap-2 border-b-2 px-3 text-sm ${
            section === "profile"
              ? "border-ink font-medium text-ink"
              : "border-transparent text-muted hover:text-ink"
          }`}
          onClick={() => setSection("profile")}
        >
          <User size={14} />
          Profile
        </button>
        <button
          type="button"
          className={`inline-flex h-9 items-center gap-2 border-b-2 px-3 text-sm ${
            section === "llm" ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink"
          }`}
          onClick={() => setSection("llm")}
        >
          <KeyRound size={14} />
          LLM
        </button>
      </nav>

      {error ? (
        <div className="mt-4">
          <AlertBanner tone="destructive" title="Something went wrong">
            {error}
          </AlertBanner>
        </div>
      ) : null}
      {notice ? (
        <div className="mt-4">
          <AlertBanner tone="success" title="Saved">
            {notice}
          </AlertBanner>
        </div>
      ) : null}

      {section === "profile" ? (
        <div className="mt-5 space-y-4">
          {me?.hosted_mode && me.user ? (
            <>
              <SettingsCard
                title="Public profile"
                description="This is how other people see the book across PasseyFi."
                footer={
                  <SettingsFooter hint="A public handle is required before the portfolio can be shared.">
                    <button
                      type="button"
                      className={btnPrimary}
                      disabled={busy}
                      onClick={() => {
                        void saveProfile();
                      }}
                    >
                      Save changes
                    </button>
                  </SettingsFooter>
                }
              >
                <SettingsRow label="Free starter runs" hint={`${remaining} runs left on this account.`}>
                  <div className="h-2 overflow-hidden rounded-full bg-hover">
                    <div
                      className="h-full rounded-full bg-slate"
                      style={{
                        width: `${Math.min(100, ((me.free_runs_used || 0) / Math.max(1, me.free_runs_limit || 10)) * 100)}%`,
                      }}
                    />
                  </div>
                </SettingsRow>
                <SettingsRow label="Handle" hint="Your public handle. It appears in the portfolio link.">
                  <input
                    className={`mono ${field}`}
                    value={handle}
                    autoComplete="off"
                    onChange={(event) => setHandle(event.target.value.toLowerCase())}
                  />
                </SettingsRow>
                <SettingsRow label="Public portfolio" hint="Allow other people to open the book from the share link.">
                  <div className="flex items-center gap-3">
                    <Switch
                      checked={portfolioPublic}
                      onChange={setPortfolioPublic}
                      label="Make Portfolio Public"
                    />
                    <span className="text-sm">{portfolioPublic ? "Public" : "Private"}</span>
                  </div>
                </SettingsRow>
                {sharePath ? (
                  <SettingsRow label="Share link" hint="Anyone with this path can open a public book.">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="mono text-sm">{sharePath}</span>
                      <button type="button" className={`${btnOutline} ${btnSm}`} onClick={() => void copyShareLink()}>
                        {copiedShare ? "Copied" : "Copy link"}
                      </button>
                    </div>
                  </SettingsRow>
                ) : null}
              </SettingsCard>

              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  void saveEmail();
                }}
              >
                <SettingsCard
                  title="Email"
                  description="Update the address used to sign in."
                  footer={
                    <SettingsFooter hint="Confirm with the current password.">
                      <button type="submit" className={btnPrimary} disabled={busy}>
                        Update email
                      </button>
                    </SettingsFooter>
                  }
                >
                  <SettingsRow label="Email" hint="Only verified addresses can be shown on the profile.">
                    <input
                      className={field}
                      type="email"
                      autoComplete="email"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                    />
                  </SettingsRow>
                  <SettingsRow label="Current password" hint="Required to change the account email.">
                    <input
                      className={field}
                      type="password"
                      autoComplete="current-password"
                      value={emailPassword}
                      onChange={(event) => setEmailPassword(event.target.value)}
                    />
                  </SettingsRow>
                </SettingsCard>
              </form>

              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  void savePassword();
                }}
              >
                <SettingsCard
                  title="Password"
                  description="Choose a new password for this account."
                  footer={
                    <SettingsFooter hint="The new password must match the confirmation field.">
                      <button type="submit" className={btnPrimary} disabled={busy}>
                        Change password
                      </button>
                    </SettingsFooter>
                  }
                >
                  <SettingsRow label="Current password" hint="Enter the password you use today.">
                    <input
                      className={field}
                      type="password"
                      autoComplete="current-password"
                      value={currentPassword}
                      onChange={(event) => setCurrentPassword(event.target.value)}
                    />
                  </SettingsRow>
                  <SettingsRow label="New password" hint="Use a password you have not used here before.">
                    <input
                      className={field}
                      type="password"
                      autoComplete="new-password"
                      value={nextPassword}
                      onChange={(event) => setNextPassword(event.target.value)}
                    />
                  </SettingsRow>
                  <SettingsRow label="Confirm new password" hint="Repeat the new password.">
                    <input
                      className={field}
                      type="password"
                      autoComplete="new-password"
                      value={confirmPassword}
                      onChange={(event) => setConfirmPassword(event.target.value)}
                    />
                  </SettingsRow>
                </SettingsCard>
              </form>
            </>
          ) : (
            <SettingsCard
              title="Public profile"
              description="Sharing is available after hosted sign-in."
            >
              <div className="px-5 py-4 text-sm text-muted">
                {me?.hosted_mode
                  ? "Sign in to set a public handle and share the portfolio."
                  : "Local mode keeps the book on this machine. Hosted sharing is available after sign-in."}
              </div>
            </SettingsCard>
          )}
        </div>
      ) : (
        <form
          className="mt-5"
          autoComplete="off"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <SettingsCard
            title="Model connection"
            description="Plug in your own provider key. Saving a key switches PasseyFi from Demo Mode to Live LLM Mode."
            footer={
              <SettingsFooter hint="Test the connection after saving a key.">
                <button
                  type="button"
                  className={btnOutline}
                  disabled={busy}
                  onClick={() => {
                    void testConnection();
                  }}
                >
                  Test connection
                </button>
                <button type="submit" className={btnPrimary} disabled={busy}>
                  Save changes
                </button>
              </SettingsFooter>
            }
          >
            <SettingsRow label="Provider" hint="The service that hosts the model.">
              <select
                className={field}
                value={provider}
                onChange={(event) => applyProvider(event.target.value as LLMProvider)}
              >
                {PROVIDERS.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </select>
            </SettingsRow>
            <SettingsRow label="API key" hint="Stored locally. Leave the masked value unchanged to keep the current key.">
              <input
                type="text"
                name="llm-api-key"
                autoComplete="off"
                autoCorrect="off"
                autoCapitalize="off"
                spellCheck={false}
                data-1p-ignore="true"
                data-lpignore="true"
                className={`mono ${field}`}
                value={apiKey}
                placeholder={provider === "ollama" ? "Optional for local Ollama" : "Paste provider API key"}
                onChange={(event) => setApiKey(event.target.value)}
              />
            </SettingsRow>
            <SettingsRow label="Model preset" hint="Pick a known model, or choose Custom model.">
              <select
                className={`mono ${field}`}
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
            </SettingsRow>
            <SettingsRow label="Custom model" hint="Override the preset with any model id the provider accepts.">
              <input
                className={`mono ${field}`}
                value={customModel}
                onChange={(event) => {
                  setCustomModel(event.target.value);
                  setModel(event.target.value);
                }}
              />
            </SettingsRow>
            <SettingsRow label="Base URL" hint="Optional override for a compatible endpoint.">
              <input
                className={`mono ${field}`}
                value={baseUrl}
                placeholder={provider === "ollama" ? "http://127.0.0.1:11434" : "Optional override"}
                onChange={(event) => setBaseUrl(event.target.value)}
              />
            </SettingsRow>
            <SettingsRow label="Search provider" hint="Used when an agent needs public web results.">
              <select
                className={field}
                value={searchProvider}
                onChange={(event) => setSearchProvider(event.target.value as SearchProvider)}
              >
                {SEARCH_PROVIDERS.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </select>
            </SettingsRow>
            <SettingsRow label="Search API key" hint="Not required for DuckDuckGo.">
              <input
                type="text"
                name="search-api-key"
                autoComplete="off"
                autoCorrect="off"
                autoCapitalize="off"
                spellCheck={false}
                data-1p-ignore="true"
                data-lpignore="true"
                className={`mono ${field}`}
                value={searchKey}
                placeholder={searchProvider === "duckduckgo" ? "Not required for DuckDuckGo" : "Paste search API key"}
                onChange={(event) => setSearchKey(event.target.value)}
              />
            </SettingsRow>
            <SettingsRow label="External MCP servers" hint="Optional tools the agents can call.">
              <div className="overflow-hidden rounded-lg border border-line">
                <button
                  type="button"
                  className="flex w-full items-center justify-between px-3 py-2 text-left text-sm"
                  onClick={() => setMcpOpen((open) => !open)}
                >
                  <span>{mcpServers.length} configured</span>
                  <span className="text-xs text-muted">{mcpOpen ? "Hide" : "Show"}</span>
                </button>
                {mcpOpen ? (
                  <div className="space-y-3 border-t border-line p-3">
                    {mcpServers.map((server, index) => (
                      <div key={`${server.name}-${index}`} className="grid gap-2 rounded-lg border border-line p-3">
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
                        <div className="flex items-center gap-3">
                          <Switch
                            checked={server.enabled}
                            label={`Enable ${server.name || "MCP server"}`}
                            onChange={(enabled) =>
                              setMcpServers((rows) =>
                                rows.map((item, itemIndex) => (itemIndex === index ? { ...item, enabled } : item)),
                              )
                            }
                          />
                          <span className="text-sm">Enabled</span>
                        </div>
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
            </SettingsRow>
          </SettingsCard>
        </form>
      )}
    </div>
  );
}
