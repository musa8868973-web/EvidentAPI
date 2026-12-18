import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const navigate = useNavigate();
  const { refreshSession, enterDemoMode } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "register") {
        await api.auth.register(email, password);
      } else {
        await api.auth.login(email, password);
      }
      await refreshSession();
      navigate("/");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to reach the EvidentAPI backend.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen bg-canvas">
      <div className="hidden w-96 flex-col justify-between bg-nav p-8 text-white lg:flex">
        <div className="flex items-center gap-2.5">
          <img src="/favicon.png" alt="EvidentAPI" className="h-8 w-8 object-contain" />
          <span className="text-xl font-semibold tracking-tight">EvidentAPI</span>
        </div>
        <div>
          <h1 className="text-2xl font-semibold leading-snug">
            Reliability. Backed by Evidence.
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-white/65">
            Monitor APIs, detect confirmed incidents, track missing-evidence gaps, and generate
            auditable SLA PDF reports.
          </p>
        </div>
        <div className="font-mono text-xs text-white/40">EvidentAPI v1.0.0</div>
      </div>

      <div className="flex flex-1 items-center justify-center p-6">
        <div className="w-full max-w-md rounded-2xl border border-hairline bg-card p-8 shadow-sm">
          <div className="mb-6 flex items-center gap-2.5 lg:hidden">
            <img src="/favicon.png" alt="EvidentAPI" className="h-7 w-7 object-contain" />
            <span className="text-lg font-semibold text-ink">EvidentAPI</span>
          </div>

          <h2 className="text-xl font-semibold text-ink">
            {mode === "login" ? "Sign in to EvidentAPI" : "Create your EvidentAPI account"}
          </h2>
          <p className="mt-1 text-sm text-ink-secondary">
            {mode === "login"
              ? "Enter your credentials to access your team workspace."
              : "Passwords must be 12–128 characters."}
          </p>

          {error ? (
            <div className="mt-4 rounded-lg border border-alert-fg/25 bg-alert-bg px-3 py-2 text-xs text-alert-fg">
              {error}
            </div>
          ) : null}

          <form onSubmit={onSubmit} className="mt-5 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                Work Email
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink outline-none focus:border-teal"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                Password
              </label>
              <input
                type="password"
                required
                minLength={mode === "register" ? 12 : 1}
                maxLength={128}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink outline-none focus:border-teal"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-teal px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-teal/90 disabled:opacity-60"
            >
              {submitting
                ? "Please wait..."
                : mode === "login"
                  ? "Sign in"
                  : "Create account"}
            </button>
          </form>

          <div className="mt-5 flex items-center justify-between border-t border-hairline pt-4 text-xs text-ink-secondary">
            <button
              type="button"
              onClick={() => navigate(mode === "login" ? "/register" : "/login")}
              className="font-medium text-teal hover:underline"
            >
              {mode === "login" ? "Need an account? Register" : "Already have an account? Sign in"}
            </button>

            <button
              type="button"
              onClick={() => {
                enterDemoMode();
                navigate("/");
              }}
              className="font-medium text-ink-secondary underline hover:text-ink"
            >
              Preview Demo UI
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
