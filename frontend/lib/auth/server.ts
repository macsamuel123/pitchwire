/**
 * The app's auth instance (M35), created on first use so `next build` never needs a database
 * or a secret. Server-only.
 */
import { Pool } from "pg";
import { createAuth, type AuthDatabase, type AuthInstance, type Email } from "./core";

const DEFAULT_SQLITE_FILE = ".auth.db";

function database(): AuthDatabase {
  const url = process.env.AUTH_DATABASE_URL ?? "";
  if (/^postgres(ql)?:\/\//.test(url)) return new Pool({ connectionString: url });
  if (process.env.VERCEL) {
    throw new Error("AUTH_DATABASE_URL must be your Postgres (Neon) URL on Vercel; its disk is not kept.");
  }
  // node:sqlite ships with Node 22. getBuiltinModule keeps the bundler from resolving it.
  const sqlite = process.getBuiltinModule("node:sqlite") as { DatabaseSync: new (path: string) => unknown };
  return new sqlite.DatabaseSync(url.replace(/^file:/, "") || DEFAULT_SQLITE_FILE) as AuthDatabase;
}

function secret(): string {
  const value = process.env.BETTER_AUTH_SECRET ?? "";
  if (value.length >= 32) return value;
  throw new Error("BETTER_AUTH_SECRET must be set to at least 32 random characters (openssl rand -base64 32).");
}

/** Ask the backend for a new workspace (M42). Server to server: no X-Workspace-Id header. */
async function createWorkspace(name: string): Promise<number> {
  const backend = process.env.BACKEND_URL;
  const token = process.env.API_TOKEN;
  if (!backend || !token) throw new Error("BACKEND_URL and API_TOKEN are needed to create workspaces.");
  const res = await fetch(`${backend.replace(/\/$/, "")}/admin/workspaces`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "content-type": "application/json" },
    body: JSON.stringify({ name }),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`The backend could not create a workspace (${res.status}).`);
  return Number(((await res.json()) as { id: number }).id);
}

/**
 * How confirmation emails go out (M42): Resend when RESEND_API_KEY and EMAIL_FROM are set.
 * AUTH_EMAIL_OUTBOX (a file path) writes them to a file instead, for local runs and e2e only.
 */
function emailSender(): ((email: Email) => Promise<void>) | undefined {
  const outbox = process.env.AUTH_EMAIL_OUTBOX;
  if (outbox) {
    if (process.env.VERCEL_ENV === "production") throw new Error("AUTH_EMAIL_OUTBOX is for local runs only.");
    const fs = process.getBuiltinModule("node:fs") as typeof import("node:fs");
    return async (email) => fs.appendFileSync(outbox, JSON.stringify(email) + "\n");
  }
  const key = process.env.RESEND_API_KEY;
  const from = process.env.EMAIL_FROM;
  if (!key || !from) return undefined;
  return async (email) => {
    const res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { Authorization: `Bearer ${key}`, "content-type": "application/json" },
      body: JSON.stringify({ from, to: [email.to], subject: email.subject, text: email.text, html: email.html }),
    });
    if (!res.ok) throw new Error(`The confirmation email could not be sent (${res.status}).`);
  };
}

function google() {
  const clientId = process.env.GOOGLE_CLIENT_ID;
  const clientSecret = process.env.GOOGLE_CLIENT_SECRET;
  return clientId && clientSecret ? { clientId, clientSecret } : undefined;
}

export function openSignup(): boolean {
  return process.env.OPEN_SIGNUP === "true";
}

let instance: AuthInstance | null = null;

export function getAuth(): AuthInstance {
  instance ??= createAuth(database(), secret(), {
    baseURL: process.env.BETTER_AUTH_URL || undefined,
    rateLimit: process.env.AUTH_RATE_LIMIT !== "off",
    openSignup: openSignup(),
    createWorkspace,
    sendEmail: emailSender(),
    google: google(),
  });
  return instance;
}

/** The signed-in user for a request, or null. */
export async function sessionFor(headers: Headers) {
  const current = getAuth();
  await current.ready();
  return current.auth.api.getSession({ headers });
}
