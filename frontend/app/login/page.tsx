"use client";

/**
 * Sign in (M35). On a brand-new deployment with no accounts, the same page creates the
 * owner account instead; after that, sign-up is closed and the owner adds teammates.
 */
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { authClient } from "@/lib/auth/client";
import { useConfig } from "@/lib/use-config";
import { BrandMark } from "@/components/ui/brand-mark";
import { TextField } from "@/components/settings/fields";

function safeNext(value: string | null): string {
  // Only same-site paths: never redirect to another origin after sign-in.
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}

function LoginForm() {
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const { data: status, isLoading } = useQuery({
    queryKey: ["account", "status"],
    queryFn: async () => {
      const res = await fetch("/api/account/status", { cache: "no-store" });
      if (!res.ok) throw new Error("Couldn't reach the server");
      return (await res.json()) as { has_users: boolean };
    },
  });
  // The public config needs a session, so the brand shows only once signed in; before that, a neutral mark.
  const { data: config } = useConfig();
  const creating = status ? !status.has_users : false;
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => setError(null), [creating]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const result = creating
      ? await authClient.signUp.email({ name, email, password })
      : await authClient.signIn.email({ email, password });
    setBusy(false);
    if (result.error) {
      setError(result.error.message ?? "That didn't work. Check the details and try again.");
      return;
    }
    // A full page load, so every query starts again with the new session. A new owner goes
    // straight to the setup wizard.
    window.location.assign(creating ? "/setup" : next);
  }

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-apple-bg" data-testid="login-page">
      <div className="mx-auto flex min-h-full max-w-sm flex-col justify-center px-5 py-12">
        <div className="apple-card p-7 space-y-5">
          <div className="flex items-center gap-2.5">
            {config ? (
              <BrandMark appName={config.brand.app_name} logoUrl={config.brand.logo_url} accent={config.brand.accent} />
            ) : (
              <span className="h-8 w-8 rounded-lg bg-apple-ink" />
            )}
            <p className="text-sm font-semibold text-apple-ink">{config?.brand.app_name ?? "Sign in"}</p>
          </div>
          <div>
            <h1 className="text-xl font-semibold text-apple-ink" data-testid="login-title">
              {isLoading ? "…" : creating ? "Create the owner account" : "Sign in"}
            </h1>
            <p className="mt-1 text-sm text-apple-subtext">
              {creating
                ? "You're the first one here, so this account owns the workspace. Sign-up closes after this."
                : "Use the account the owner gave you."}
            </p>
          </div>
          <form onSubmit={submit} className="space-y-4">
            {creating && <TextField label="Your name" value={name} onChange={setName} testId="login-name" />}
            <TextField label="Email" type="email" value={email} onChange={setEmail} testId="login-email" />
            <TextField
              label="Password"
              type="password"
              hint={creating ? "At least 10 characters." : undefined}
              value={password}
              onChange={setPassword}
              testId="login-password"
            />
            {error && <p className="text-sm text-apple-red" data-testid="login-error">{error}</p>}
            <button
              type="submit"
              disabled={busy || isLoading}
              data-testid="login-submit"
              className="w-full rounded-apple-pill bg-apple-blue py-2.5 text-sm font-medium text-white shadow-apple-button hover:bg-apple-blue-hover disabled:opacity-50"
            >
              {busy ? "…" : creating ? "Create account" : "Sign in"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
