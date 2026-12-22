/**
 * Login for one company's deployment (M35), with Better Auth.
 *
 * - The first person to sign up becomes the owner. After that, sign-up through the browser is
 *   closed; only the owner adds teammates (Settings → Team), from the server.
 * - Users and sessions live in the company's own database: Postgres (Neon) when
 *   AUTH_DATABASE_URL is a postgres:// URL, otherwise a local SQLite file (demo and tests).
 * - Server-only: never import this from a client component.
 */
import { betterAuth, type BetterAuthOptions } from "better-auth";
import { APIError, createAuthMiddleware } from "better-auth/api";
import { getMigrations } from "better-auth/db/migration";

export const MIN_PASSWORD_LENGTH = 10;
export const SIGN_UP_CLOSED = "Sign-up is closed. Ask the owner to add you in Settings → Team.";

export type AuthDatabase = BetterAuthOptions["database"];

export interface AuthSettings {
  baseURL?: string;
  /** Better Auth's built-in limit on sign-in attempts per address. Off only for e2e runs. */
  rateLimit?: boolean;
}

export function authOptions(database: AuthDatabase, secret: string, settings: AuthSettings = {}): BetterAuthOptions {
  const { baseURL, rateLimit = true } = settings;
  return {
    appName: "Pitchwire",
    database,
    secret,
    baseURL,
    trustedOrigins: baseURL ? [baseURL] : undefined,
    emailAndPassword: { enabled: true, minPasswordLength: MIN_PASSWORD_LENGTH, autoSignIn: true },
    rateLimit: { enabled: rateLimit },
    // Vercel sets these to the visitor's address, so the sign-in limit counts per visitor.
    advanced: { ipAddress: { ipAddressHeaders: ["x-vercel-forwarded-for", "x-forwarded-for", "x-real-ip"] } },
    session: { expiresIn: 60 * 60 * 24 * 14, updateAge: 60 * 60 * 24 },
    hooks: {
      before: createAuthMiddleware(async (ctx) => {
        if (ctx.path !== "/sign-up/email") return;
        // A browser request (it carries a Request) may only create the first account.
        // The owner adds teammates from the server, which calls the API without one.
        if (!ctx.request) return;
        const users = await ctx.context.internalAdapter.countTotalUsers();
        if (users > 0) throw new APIError("FORBIDDEN", { message: SIGN_UP_CLOSED });
      }),
    },
  };
}

export function createAuth(database: AuthDatabase, secret: string, settings: AuthSettings = {}) {
  const options = authOptions(database, secret, settings);
  const auth = betterAuth(options);
  let ready: Promise<void> | null = null;
  return {
    auth,
    /** Create or update the auth tables once per process. */
    ready(): Promise<void> {
      ready ??= getMigrations(options).then(({ runMigrations }) => runMigrations());
      return ready;
    },
  };
}

export type AuthInstance = ReturnType<typeof createAuth>;

export interface Member {
  id: string;
  name: string;
  email: string;
  createdAt: string;
  isOwner: boolean;
}

/** Everyone who can sign in, oldest first; the oldest account is the owner. */
export async function listMembers(instance: AuthInstance): Promise<Member[]> {
  await instance.ready();
  const ctx = await instance.auth.$context;
  const users = await ctx.internalAdapter.listUsers(500, 0, { field: "createdAt", direction: "asc" });
  return users.map((u, i) => ({
    id: u.id,
    name: u.name,
    email: u.email,
    createdAt: new Date(u.createdAt).toISOString(),
    isOwner: i === 0,
  }));
}

export async function hasUsers(instance: AuthInstance): Promise<boolean> {
  await instance.ready();
  const ctx = await instance.auth.$context;
  return (await ctx.internalAdapter.countTotalUsers()) > 0;
}

export class TeamError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function requireOwner(instance: AuthInstance, userId: string): Promise<Member[]> {
  const members = await listMembers(instance);
  if (members[0]?.id !== userId) throw new TeamError(403, "Only the owner can change the team.");
  return members;
}

/** The owner adds a teammate with a starting password they pass on themselves. */
export async function addMember(
  instance: AuthInstance,
  ownerId: string,
  input: { name: string; email: string; password: string },
): Promise<Member> {
  const members = await requireOwner(instance, ownerId);
  const email = input.email.trim().toLowerCase();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw new TeamError(422, "Enter a valid email.");
  if (!input.name.trim()) throw new TeamError(422, "Enter their name.");
  if (input.password.length < MIN_PASSWORD_LENGTH)
    throw new TeamError(422, `The password needs at least ${MIN_PASSWORD_LENGTH} characters.`);
  if (members.some((m) => m.email === email)) throw new TeamError(409, "That email already has an account.");
  // No Request object: this is the server acting for the owner, so the sign-up hook allows it.
  const result = await instance.auth.api.signUpEmail({
    body: { name: input.name.trim(), email, password: input.password },
  });
  return {
    id: result.user.id,
    name: result.user.name,
    email: result.user.email,
    createdAt: new Date(result.user.createdAt).toISOString(),
    isOwner: false,
  };
}

/** The owner removes a teammate; their sessions end at once. The owner can't remove themselves. */
export async function removeMember(instance: AuthInstance, ownerId: string, memberId: string): Promise<void> {
  const members = await requireOwner(instance, ownerId);
  if (memberId === ownerId) throw new TeamError(422, "The owner can't be removed.");
  if (!members.some((m) => m.id === memberId)) throw new TeamError(404, "No such teammate.");
  const ctx = await instance.auth.$context;
  await ctx.internalAdapter.deleteUserSessions(memberId);
  await ctx.internalAdapter.deleteUser(memberId);
}
