import { useState } from "react";
import { signInWithPassword, signInWithProvider, signUpWithPassword } from "../auth";

interface SignInModalProps {
  open: boolean;
  onClose: () => void;
  onSignedIn?: () => void;
}

export function SignInModal({ open, onClose, onSignedIn }: SignInModalProps) {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  async function submit() {
    setBusy(true);
    setError(null);
    const identity = email.trim();
    if (!identity.includes("@") || !identity.includes(".")) {
      setError("email: Must be a valid email address.");
      setBusy(false);
      return;
    }
    if (mode === "signup" && password.length < 8) {
      setError("password: Must be at least 8 character(s).");
      setBusy(false);
      return;
    }
    try {
      if (mode === "signup") {
        await signUpWithPassword(identity, password);
      } else {
        await signInWithPassword(identity, password);
      }
      onSignedIn?.();
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Sign in failed");
    } finally {
      setBusy(false);
    }
  }

  async function oauth(provider: "google" | "github") {
    setBusy(true);
    setError(null);
    try {
      await signInWithProvider(provider);
      onSignedIn?.();
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "OAuth sign in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4">
      <div className="w-full max-w-md border border-line bg-surface p-5">
        <p className="text-[11px] uppercase tracking-[0.16em] text-muted">ThesisOS</p>
        <h2 className="serif mt-1 text-3xl">Sign in to run the book</h2>
        <p className="mt-2 text-sm text-muted">
          Fork theses, ingest research, and get 10 free AI runs. Email and password work immediately for local hosted testing.
        </p>
        <div className="mt-4 space-y-3">
          <label className="block text-sm">
            Email
            <input
              className="mt-1 w-full border border-line bg-paper px-2 py-1.5"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label className="block text-sm">
            Password
            <input
              className="mt-1 w-full border border-line bg-paper px-2 py-1.5"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error ? <p className="whitespace-pre-line text-sm text-crimson">{error}</p> : null}
          <button
            type="button"
            className="w-full border border-slate bg-slate px-3 py-2 text-sm text-paper disabled:opacity-50"
            disabled={busy}
            onClick={() => {
              void submit();
            }}
          >
            {mode === "signup" ? "Create account" : "Sign in with email"}
          </button>
          <button
            type="button"
            className="w-full border border-line px-3 py-2 text-sm hover:bg-hover"
            onClick={() => setMode(mode === "signup" ? "signin" : "signup")}
          >
            {mode === "signup" ? "Have an account? Sign in" : "Need an account? Create one"}
          </button>
          <button
            type="button"
            className="w-full border border-line px-3 py-2 text-sm hover:bg-hover disabled:opacity-50"
            disabled={busy}
            onClick={() => {
              void oauth("google");
            }}
          >
            Continue with Google
          </button>
          <button
            type="button"
            className="w-full border border-line px-3 py-2 text-sm hover:bg-hover disabled:opacity-50"
            disabled={busy}
            onClick={() => {
              void oauth("github");
            }}
          >
            Continue with GitHub
          </button>
          <button type="button" className="w-full px-3 py-2 text-sm text-muted" onClick={onClose}>
            Keep browsing the showcase
          </button>
        </div>
      </div>
    </div>
  );
}
