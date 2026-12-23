"use client";

/**
 * Sign in, and create an account (M35, M37).
 *
 * - A brand-new deployment with no accounts creates the owner account here.
 * - After that, "Create an account" needs the owner's invite link (Settings → Team). The link
 *   opens this page with ?invite=…; pasting the link or its code works too.
 */
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { authClient } from "@/lib/auth/client";
import { useConfig } from "@/lib/use-config";
import { BrandMark } from "@/components/ui/brand-mark";
import { TextField } from "@/components/settings/fields";
import { inviteToken } from "@/lib/invite";

const INVITE_HEADER = "x-invite-token";

type Mode = "owner" | "signin" | "signup";

function safeNext(value: string | null): string {
  // Only same-site paths: never redirect to another origin after sign-in.
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}

async function checkInvite(token: string): Promise<boolean> {
  if (!token) return false;
  const res = await fetch(`/api/account/invite/check?token=${encodeURIComponent(token)}`, { cache: "no-store" });
  return res.ok && ((await res.json()) as { valid: boolean }).valid;
}

function LoginForm() {
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const linkToken = params.get("invite") ?? "";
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

  const [wantsSignup, setWantsSignup] = useState(Boolean(linkToken) || params.get("mode") === "signup");
  const mode: Mode = status && !status.has_users ? "owner" : wantsSignup ? "signup" : "signin";

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [pasted, setPasted] = useState("");
  const [token, setToken] = useState("");
  const [inviteOk, setInviteOk] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => setError(null), [mode]);

  // An invite link opens this page with ?invite=…: check it straight away.
  useEffect(() => {
    if (!linkToken) return;
    setToken(linkToken);
    checkInvite(linkToken).then(setInviteOk);
  }, [linkToken]);

  async function usePastedInvite() {
    const candidate = inviteToken(pasted);
    setError(null);
    if (!candidate) return setError("Paste the whole invite link, or the code at its end.");
    const ok = await checkInvite(candidate);
    setToken(candidate);
    setInviteOk(ok);
    if (!ok) setError("That invite link isn't valid any more. Ask the owner for a new one.");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const result =
      mode === "signin"
        ? await authClient.signIn.email({ email, password })
        : await authClient.signUp.email({
            name,
            email,
            password,
            fetchOptions: mode === "signup" ? { headers: { [INVITE_HEADER]: token } } : undefined,
          });
    setBusy(false);
    if (result.error) {
      setError(result.error.message ?? "That didn't work. Check the details and try again.");
      return;
    }
    // A full page load, so every query starts again with the new session. A new owner goes
    // straight to the setup wizard.
    window.location.assign(mode === "owner" ? "/setup" : next);
  }

  const title = isLoading ? "…" : mode === "owner" ? "Create the owner account" : mode === "signup" ? "Create an account" : "Sign in";
  const blurb =
    mode === "owner"
      ? "You're the first one here, so this account owns the workspace. After this, new people join with an invite link."
      : mode === "signup"
        ? "You need an invite link from the workspace owner."
        : "Sign in to your workspace.";
  const showCredentials = mode !== "signup" || inviteOk === true;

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
            <p className="text-sm font-semibold text-apple-ink">{config?.brand.app_name ?? "Pitchwire"}</p>
          </div>
          <div>
            <h1 className="text-xl font-semibold text-apple-ink" data-testid="login-title">{title}</h1>
            <p className="mt-1 text-sm text-apple-subtext">{blurb}</p>
          </div>

          {mode === "signup" && inviteOk !== true && (
            <div className="space-y-3" data-testid="invite-step">
              <TextField
                label="Invite link"
                value={pasted}
                onChange={setPasted}
                placeholder="https://…/login?invite=…"
                testId="invite-input"
              />
              <button
                type="button"
                onClick={usePastedInvite}
                data-testid="invite-continue"
                className="w-full rounded-apple-pill border border-apple-divider bg-white py-2.5 text-sm font-medium text-apple-ink hover:bg-apple-bg"
              >
                Continue
              </button>
              {linkToken && inviteOk === false && !error && (
                <p className="text-sm text-apple-red" data-testid="invite-invalid">
                  This invite link has expired or been replaced. Ask the owner for a new one.
                </p>
              )}
            </div>
          )}

          {showCredentials && (
            <form onSubmit={submit} className="space-y-4">
              {mode !== "signin" && <TextField label="Your name" value={name} onChange={setName} testId="login-name" />}
              <TextField label="Email" type="email" value={email} onChange={setEmail} testId="login-email" />
              <TextField
                label="Password"
                type="password"
                hint={mode !== "signin" ? "At least 10 characters." : undefined}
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
                {busy ? "…" : mode === "signin" ? "Sign in" : "Create account"}
              </button>
            </form>
          )}
          {!showCredentials && error && <p className="text-sm text-apple-red" data-testid="login-error">{error}</p>}

          {mode === "signin" && (
            <p className="text-center text-sm text-apple-subtext">
              New here?{" "}
              <button type="button" onClick={() => setWantsSignup(true)} className="font-medium text-apple-blue" data-testid="create-account">
                Create an account
              </button>
            </p>
          )}
          {mode === "signup" && (
            <p className="text-center text-sm text-apple-subtext">
              Already have an account?{" "}
              <button type="button" onClick={() => setWantsSignup(false)} className="font-medium text-apple-blue" data-testid="back-to-signin">
                Sign in
              </button>
            </p>
          )}
        </div>
        <p className="mt-6 text-center text-xs text-apple-subtext">
          <Link href="/welcome" className="hover:text-apple-ink">What is Pitchwire?</Link>
        </p>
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
