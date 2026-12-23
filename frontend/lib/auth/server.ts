/**
 * The app's auth instance (M35), created on first use so `next build` never needs a database
 * or a secret. Server-only.
 */
import { Pool } from "pg";
import { createAuth, type AuthDatabase, type AuthInstance } from "./core";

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

let instance: AuthInstance | null = null;

export function getAuth(): AuthInstance {
  instance ??= createAuth(database(), secret(), {
    baseURL: process.env.BETTER_AUTH_URL || undefined,
    rateLimit: process.env.AUTH_RATE_LIMIT !== "off",
  });
  return instance;
}

/** The signed-in user for a request, or null. */
export async function sessionFor(headers: Headers) {
  const current = getAuth();
  await current.ready();
  return current.auth.api.getSession({ headers });
}
