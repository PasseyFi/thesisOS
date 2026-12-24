const TOKEN_KEY = "thesisos-pb-token";
const RECORD_KEY = "thesisos-pb-record";

export interface PocketBaseAuthRecord {
  id: string;
  email?: string;
  handle?: string;
}

function pbBase(): string {
  const raw = import.meta.env.VITE_PB_URL || "http://localhost:8090";
  return String(raw).replace(/\/$/, "");
}

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getStoredRecord(): PocketBaseAuthRecord | null {
  try {
    const raw = localStorage.getItem(RECORD_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as PocketBaseAuthRecord;
    return parsed?.id ? parsed : null;
  } catch {
    return null;
  }
}

function storeSession(token: string, record: PocketBaseAuthRecord | null): void {
  try {
    localStorage.setItem(TOKEN_KEY, token);
    if (record) localStorage.setItem(RECORD_KEY, JSON.stringify(record));
  } catch {
    // Ignore private-mode storage failures.
  }
}

export function clearSession(): void {
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(RECORD_KEY);
  } catch {
    // Ignore private-mode storage failures.
  }
}

interface PocketBaseFieldError {
  code?: string;
  message?: string;
}

interface PocketBaseErrorPayload {
  message?: string;
  data?: Record<string, PocketBaseFieldError | string>;
}

function formatPocketBaseError(payload: PocketBaseErrorPayload, status: number): string {
  const fieldErrors = Object.entries(payload.data ?? {})
    .map(([field, detail]) => {
      const message = typeof detail === "string" ? detail : detail?.message;
      if (!message) return "";
      const label = field === "passwordConfirm" ? "password confirmation" : field;
      return `${label}: ${message}`;
    })
    .filter(Boolean);
  if (fieldErrors.length > 0) {
    return fieldErrors.join("\n");
  }
  return payload.message || `PocketBase request failed (${status})`;
}

async function pbJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${pbBase()}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  const payload = (await response.json().catch(() => ({}))) as T & PocketBaseErrorPayload;
  if (!response.ok) {
    throw new Error(formatPocketBaseError(payload, response.status));
  }
  return payload;
}

export async function getAccessToken(): Promise<string | null> {
  const token = getStoredToken();
  if (!token) return null;
  try {
    const payload = await pbJson<{ token: string; record: PocketBaseAuthRecord }>(
      "/api/collections/users/auth-refresh",
      { method: "POST", headers: { Authorization: token } },
    );
    storeSession(payload.token, payload.record);
    return payload.token;
  } catch {
    clearSession();
    return null;
  }
}

export async function signInWithPassword(email: string, password: string): Promise<void> {
  const payload = await pbJson<{ token: string; record: PocketBaseAuthRecord }>(
    "/api/collections/users/auth-with-password",
    { method: "POST", body: JSON.stringify({ identity: email, password }) },
  );
  storeSession(payload.token, payload.record);
}

export async function signUpWithPassword(email: string, password: string): Promise<void> {
  await pbJson("/api/collections/users/records", {
    method: "POST",
    body: JSON.stringify({
      email,
      password,
      passwordConfirm: password,
      emailVisibility: false,
    }),
  });
  await signInWithPassword(email, password);
}

interface AuthProvider {
  name: string;
  authUrl: string;
  codeVerifier: string;
  state: string;
}

export async function signInWithProvider(providerName: "google" | "github"): Promise<void> {
  const methods = await pbJson<{
    oauth2?: { providers?: AuthProvider[] };
    authProviders?: AuthProvider[];
  }>("/api/collections/users/auth-methods");
  const providers = methods.oauth2?.providers ?? methods.authProviders ?? [];
  const matched = providers.find((item) => item.name === providerName);
  if (!matched) {
    throw new Error(`${providerName} OAuth is not enabled in PocketBase.`);
  }
  const provider: AuthProvider = matched;
  const redirectUrl = `${pbBase()}/api/oauth2-redirect`;
  const authUrl = provider.authUrl.includes("redirectUrl=")
    ? provider.authUrl
    : `${provider.authUrl}${provider.authUrl.includes("?") ? "&" : "?"}redirectUrl=${encodeURIComponent(redirectUrl)}`;
  const opened = window.open(authUrl, "thesisos-oauth", "width=520,height=720");
  if (!opened) {
    throw new Error("Allow popups to sign in with OAuth.");
  }
  const popup: Window = opened;
  const code = await new Promise<string>((resolve, reject) => {
    const timer = window.setInterval(() => {
      if (popup.closed) {
        window.clearInterval(timer);
        window.removeEventListener("message", onMessage);
        reject(new Error("OAuth window closed before sign-in completed."));
      }
    }, 400);
    function onMessage(event: MessageEvent) {
      const data = event.data as { code?: string; state?: string } | null;
      if (!data?.code) return;
      if (data.state && data.state !== provider.state) return;
      window.clearInterval(timer);
      window.removeEventListener("message", onMessage);
      popup.close();
      resolve(data.code);
    }
    window.addEventListener("message", onMessage);
  });
  const payload = await pbJson<{ token: string; record: PocketBaseAuthRecord }>(
    "/api/collections/users/auth-with-oauth2",
    {
      method: "POST",
      body: JSON.stringify({
        provider: providerName,
        code,
        codeVerifier: provider.codeVerifier,
        redirectUrl,
      }),
    },
  );
  storeSession(payload.token, payload.record);
}

async function patchCurrentUser(payload: Record<string, string>): Promise<PocketBaseAuthRecord> {
  const token = getStoredToken();
  const record = getStoredRecord();
  if (!token || !record?.id) {
    throw new Error("Sign in required");
  }
  const updated = await pbJson<PocketBaseAuthRecord>(`/api/collections/users/records/${record.id}`, {
    method: "PATCH",
    headers: { Authorization: token },
    body: JSON.stringify(payload),
  });
  storeSession(token, { ...record, ...updated });
  return updated;
}

export async function updateAccountEmail(email: string, currentPassword: string): Promise<void> {
  await patchCurrentUser({
    email: email.trim(),
    oldPassword: currentPassword,
  });
  await signInWithPassword(email.trim(), currentPassword);
}

export async function updateAccountPassword(
  currentPassword: string,
  nextPassword: string,
  email: string,
): Promise<void> {
  await patchCurrentUser({
    oldPassword: currentPassword,
    password: nextPassword,
    passwordConfirm: nextPassword,
  });
  await signInWithPassword(email, nextPassword);
}

export async function signOut(): Promise<void> {
  clearSession();
}
