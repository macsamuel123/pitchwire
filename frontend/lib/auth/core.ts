/**
 * Login and workspaces (M35, M37, M42), with Better Auth.
 *
 * - Every account belongs to one workspace (`workspaceId` on the user) as its owner or a member.
 *   The dashboard's proxy sends that id to the backend, which keeps each workspace's data apart.
 * - The first account on a deployment owns workspace 1 (self-hosting works as before).
 * - After that, someone holding a workspace's invite link joins that workspace as a member.
 * - With open sign-up on (the hosted service), anyone else who signs up gets a new workspace of
 *   their own, created by the backend, and owns it. With it off, sign-up needs an invite link.
 * - Owners can also add teammates from Settings → Team (the server acting, with no Request).
 * - When an email sender is configured, an address must be confirmed by link before sign-in.
 * - Users and sessions live in the deployment's own database: Postgres (Neon) when
 *   AUTH_DATABASE_URL is a postgres:// URL, otherwise a local SQLite file (demo and tests).
 * - Server-only: never import this from a client component.
 */
import { AsyncLocalStorage } from "node:async_hooks";
import { betterAuth, type BetterAuthOptions } from "better-auth";
import { APIError, createAuthMiddleware } from "better-auth/api";
import { getMigrations } from "better-auth/db/migration";

export const MIN_PASSWORD_LENGTH = 10;
export const SIGN_UP_CLOSED = "Sign-up needs an invite link. Ask the owner for one (Settings → Team).";
export const INVITE_HEADER = "x-invite-token";
/** Cookie the login page sets before "Continue with Google", so an invite also works there. */
export const INVITE_COOKIE = "pw_invite";
export const INVITE_DAYS = 7;
export const DEFAULT_WORKSPACE = 1;
const INVITE_PREFIX = "workspace-invite:";

export type AuthDatabase = BetterAuthOptions["database"];

export interface Email {
  to: string;
  subject: string;
  text: string;
  html: string;
}

export interface AuthSettings {
  baseURL?: string;
  /** Better Auth's built-in limit on sign-in attempts per address. Off only for e2e runs. */
  rateLimit?: boolean;
  /** Anyone may sign up and gets a new workspace (the hosted service). Needs `createWorkspace`. */
  openSignup?: boolean;
  /** Asks the backend for a new workspace and returns its id. */
  createWorkspace?: (name: string) => Promise<number>;
  /** Sends a confirmation email. When set, addresses must be confirmed before sign-in. */
  sendEmail?: (email: Email) => Promise<void>;
  /** "Continue with Google", when the deployment has a Google OAuth client. */
  google?: { clientId: string; clientSecret: string };
}

export type Role = "owner" | "member";

interface Placement {
  workspaceId: number;
  role: Role;
}

// Set by addMember so the user-create hook knows which workspace a teammate joins.
const placing = new AsyncLocalStorage<Placement>();

function cookieValue(header: string | null | undefined, name: string): string {
  for (const part of (header ?? "").split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return decodeURIComponent(rest.join("="));
  }
  return "";
}

function workspaceOfToken(token: string): number | null {
  const match = token.match(/^[0-9a-f]+w(\d+)$/);
  return match ? Number(match[1]) : null;
}

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

export function confirmationEmail(to: string, url: string): Email {
  return {
    to,
    subject: "Confirm your email for Pitchwire",
    text: `Open this link to confirm your email and sign in to Pitchwire:\n\n${url}\n\nIt works for one hour. If you didn't sign up, ignore this email.`,
    html: `<p>Open this link to confirm your email and sign in to Pitchwire:</p><p><a href="${escapeHtml(url)}">Confirm my email</a></p><p>It works for one hour. If you didn't sign up, ignore this email.</p>`,
  };
}

type Adapter = {
  countTotalUsers(): Promise<number>;
  findVerificationValue(identifier: string): Promise<StoredInvite | null>;
};

/** Where a new account would go, or null when sign-up isn't allowed for this request. */
async function placementFor(
  adapter: Adapter,
  headers: Headers | undefined,
  openSignup: boolean,
): Promise<Placement | "new" | null> {
  if ((await adapter.countTotalUsers()) === 0) return { workspaceId: DEFAULT_WORKSPACE, role: "owner" };
  const token = headers?.get(INVITE_HEADER) || cookieValue(headers?.get("cookie"), INVITE_COOKIE);
  const invited = workspaceOfToken(token);
  if (invited !== null && inviteMatches(await adapter.findVerificationValue(INVITE_PREFIX + invited), token)) {
    return { workspaceId: invited, role: "member" };
  }
  return openSignup ? "new" : null;
}

export function authOptions(database: AuthDatabase, secret: string, settings: AuthSettings = {}): BetterAuthOptions {
  const { baseURL, rateLimit = true, openSignup = false, createWorkspace, sendEmail, google } = settings;
  if (openSignup && !createWorkspace) throw new Error("Open sign-up needs a way to create workspaces.");
  if (openSignup && !sendEmail) {
    throw new Error("OPEN_SIGNUP=true needs RESEND_API_KEY and EMAIL_FROM, so new addresses are confirmed by email.");
  }
  return {
    appName: "Pitchwire",
    database,
    secret,
    baseURL,
    trustedOrigins: baseURL ? [baseURL] : undefined,
    emailAndPassword: {
      enabled: true,
      minPasswordLength: MIN_PASSWORD_LENGTH,
      autoSignIn: !sendEmail,
      requireEmailVerification: Boolean(sendEmail),
    },
    emailVerification: sendEmail
      ? {
          sendOnSignUp: true,
          sendOnSignIn: true,
          autoSignInAfterVerification: true,
          sendVerificationEmail: async ({ user, url }) => sendEmail(confirmationEmail(user.email, url)),
        }
      : undefined,
    socialProviders: google ? { google: { clientId: google.clientId, clientSecret: google.clientSecret } } : undefined,
    user: {
      additionalFields: {
        workspaceId: { type: "number", required: false, input: false },
        workspaceRole: { type: "string", required: false, input: false },
      },
    },
    rateLimit: { enabled: rateLimit },
    // Vercel sets these to the visitor's address, so the sign-in limit counts per visitor.
    advanced: { ipAddress: { ipAddressHeaders: ["x-vercel-forwarded-for", "x-forwarded-for", "x-real-ip"] } },
    session: { expiresIn: 60 * 60 * 24 * 14, updateAge: 60 * 60 * 24 },
    hooks: {
      before: createAuthMiddleware(async (ctx) => {
        if (ctx.path !== "/sign-up/email" || !ctx.request || placing.getStore()) return;
        if ((await placementFor(ctx.context.internalAdapter, ctx.headers, openSignup)) === null) {
          throw new APIError("FORBIDDEN", { message: SIGN_UP_CLOSED });
        }
      }),
    },
    databaseHooks: {
      user: {
        create: {
          // Decide which workspace a new account belongs to, or refuse it. This runs for every
          // way in (email sign-up, Google, the owner adding a teammate), so none can skip it.
          before: async (user, ctx) => {
            const placed = placing.getStore();
            if (placed) return { data: { ...user, workspaceId: placed.workspaceId, workspaceRole: placed.role } };
            if (!ctx) throw new APIError("FORBIDDEN", { message: SIGN_UP_CLOSED });
            const where = await placementFor(ctx.context.internalAdapter, ctx.headers, openSignup);
            if (where === null || (where === "new" && !createWorkspace)) {
              throw new APIError("FORBIDDEN", { message: SIGN_UP_CLOSED });
            }
            if (where === "new") {
              const workspaceId = await createWorkspace!(user.name || user.email);
              return { data: { ...user, workspaceId, workspaceRole: "owner" } };
            }
            return { data: { ...user, workspaceId: where.workspaceId, workspaceRole: where.role } };
          },
        },
      },
    },
  };
}

interface StoredInvite {
  value: string;
  expiresAt: Date | string;
}

function sameText(a: string, b: string): boolean {
  if (a.length !== b.length || a.length === 0) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

export function inviteMatches(invite: StoredInvite | null, token: string, now = new Date()): boolean {
  if (!invite || !token) return false;
  if (new Date(invite.expiresAt).getTime() <= now.getTime()) return false;
  return sameText(invite.value, token);
}

interface StoredUser {
  id: string;
  createdAt: Date | string;
  workspaceId?: number | null;
  workspaceRole?: string | null;
}

export function createAuth(database: AuthDatabase, secret: string, settings: AuthSettings = {}) {
  const options = authOptions(database, secret, settings);
  const auth = betterAuth(options);
  let ready: Promise<void> | null = null;

  // Accounts made before workspaces (M35–M41) all belong to workspace 1; the oldest owns it.
  async function placeEarlierAccounts(): Promise<void> {
    const ctx = await auth.$context;
    const adapter = ctx.internalAdapter;
    const unplaced = (await adapter.listUsers(10000, 0, { field: "createdAt", direction: "asc" })).filter(
      (u) => (u as StoredUser).workspaceId == null,
    );
    if (unplaced.length === 0) return;
    const owners = await adapter.countTotalUsers([
      { field: "workspaceId", value: DEFAULT_WORKSPACE },
      { field: "workspaceRole", value: "owner" },
    ]);
    for (const [i, u] of unplaced.entries()) {
      const role: Role = owners === 0 && i === 0 ? "owner" : "member";
      await adapter.updateUser(u.id, { workspaceId: DEFAULT_WORKSPACE, workspaceRole: role });
    }
  }

  return {
    auth,
    settings,
    /** Create or update the auth tables once per process. A failed attempt (the database was
     * unreachable or misconfigured) is not remembered, so the next request tries again. */
    ready(): Promise<void> {
      ready ??= getMigrations(options)
        .then(({ runMigrations }) => runMigrations())
        .then(placeEarlierAccounts)
        .catch((error: unknown) => {
          ready = null;
          throw error;
        });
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

export class TeamError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** The workspace a signed-in user belongs to (accounts from before M42 belong to workspace 1). */
export function workspaceOf(user: { workspaceId?: unknown } | null | undefined): number {
  const id = Number(user?.workspaceId);
  return Number.isInteger(id) && id > 0 ? id : DEFAULT_WORKSPACE;
}

async function userById(instance: AuthInstance, userId: string): Promise<StoredUser & { email: string }> {
  await instance.ready();
  const ctx = await instance.auth.$context;
  const user = await ctx.internalAdapter.findUserById(userId);
  if (!user) throw new TeamError(401, "Sign in first");
  return user as unknown as StoredUser & { email: string };
}

/** Everyone in the user's workspace, owner first, then oldest first. */
export async function listMembers(instance: AuthInstance, userId: string): Promise<Member[]> {
  const me = await userById(instance, userId);
  const ctx = await instance.auth.$context;
  const users = await ctx.internalAdapter.listUsers(500, 0, { field: "createdAt", direction: "asc" }, [
    { field: "workspaceId", value: workspaceOf(me) },
  ]);
  const members = users.map((u) => ({
    id: u.id,
    name: u.name,
    email: u.email,
    createdAt: new Date(u.createdAt).toISOString(),
    isOwner: (u as unknown as StoredUser).workspaceRole === "owner",
  }));
  return [...members.filter((m) => m.isOwner), ...members.filter((m) => !m.isOwner)];
}

export async function hasUsers(instance: AuthInstance): Promise<boolean> {
  await instance.ready();
  const ctx = await instance.auth.$context;
  return (await ctx.internalAdapter.countTotalUsers()) > 0;
}

async function requireOwner(instance: AuthInstance, userId: string): Promise<{ workspaceId: number; members: Member[] }> {
  const me = await userById(instance, userId);
  if (me.workspaceRole !== "owner") throw new TeamError(403, "Only the owner can change the team.");
  return { workspaceId: workspaceOf(me), members: await listMembers(instance, userId) };
}

/** The owner adds a teammate to their workspace with a starting password they pass on themselves. */
export async function addMember(
  instance: AuthInstance,
  ownerId: string,
  input: { name: string; email: string; password: string },
): Promise<Member> {
  const { workspaceId } = await requireOwner(instance, ownerId);
  const email = input.email.trim().toLowerCase();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw new TeamError(422, "Enter a valid email.");
  if (!input.name.trim()) throw new TeamError(422, "Enter their name.");
  if (input.password.length < MIN_PASSWORD_LENGTH)
    throw new TeamError(422, `The password needs at least ${MIN_PASSWORD_LENGTH} characters.`);
  const ctx = await instance.auth.$context;
  if (await ctx.internalAdapter.findUserByEmail(email)) throw new TeamError(409, "That email already has an account.");
  const result = await placing.run({ workspaceId, role: "member" }, () =>
    instance.auth.api.signUpEmail({ body: { name: input.name.trim(), email, password: input.password } }),
  );
  // The owner vouches for the address, so the teammate can sign in with the starting password.
  if (!result.user.emailVerified) await ctx.internalAdapter.updateUser(result.user.id, { emailVerified: true });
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
  const { members } = await requireOwner(instance, ownerId);
  if (memberId === ownerId) throw new TeamError(422, "The owner can't be removed.");
  if (!members.some((m) => m.id === memberId)) throw new TeamError(404, "No such teammate.");
  const ctx = await instance.auth.$context;
  await ctx.internalAdapter.deleteUserSessions(memberId);
  await ctx.internalAdapter.deleteUser(memberId);
}


// ── Invite links (M37, per workspace from M42) ──────────────────────────────
// One link per workspace: anyone holding it can create an account in that workspace until it
// expires or the owner replaces or revokes it. Only the owner can see, make or revoke it.
// The token ends in "w<workspace id>" so sign-up knows where to look it up.

export interface Invite {
  token: string;
  expiresAt: string;
}

function randomToken(workspaceId: number): string {
  const bytes = new Uint8Array(24);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("") + `w${workspaceId}`;
}

export async function currentInvite(instance: AuthInstance, ownerId: string): Promise<Invite | null> {
  const { workspaceId } = await requireOwner(instance, ownerId);
  const ctx = await instance.auth.$context;
  const invite = await ctx.internalAdapter.findVerificationValue(INVITE_PREFIX + workspaceId);
  if (!invite || new Date(invite.expiresAt).getTime() <= Date.now()) return null;
  return { token: invite.value, expiresAt: new Date(invite.expiresAt).toISOString() };
}

/** Make a new invite link, replacing any earlier one (the old link stops working). */
export async function createInvite(instance: AuthInstance, ownerId: string): Promise<Invite> {
  const { workspaceId } = await requireOwner(instance, ownerId);
  const ctx = await instance.auth.$context;
  await ctx.internalAdapter.deleteVerificationByIdentifier(INVITE_PREFIX + workspaceId);
  const expiresAt = new Date(Date.now() + INVITE_DAYS * 24 * 60 * 60 * 1000);
  const token = randomToken(workspaceId);
  await ctx.internalAdapter.createVerificationValue({ identifier: INVITE_PREFIX + workspaceId, value: token, expiresAt });
  return { token, expiresAt: expiresAt.toISOString() };
}

export async function revokeInvite(instance: AuthInstance, ownerId: string): Promise<void> {
  const { workspaceId } = await requireOwner(instance, ownerId);
  const ctx = await instance.auth.$context;
  await ctx.internalAdapter.deleteVerificationByIdentifier(INVITE_PREFIX + workspaceId);
}

/** Public check for the sign-up page: is this invite token currently valid? */
export async function inviteIsValid(instance: AuthInstance, token: string): Promise<boolean> {
  await instance.ready();
  const workspaceId = workspaceOfToken(token);
  if (workspaceId === null) return false;
  const ctx = await instance.auth.$context;
  return inviteMatches(await ctx.internalAdapter.findVerificationValue(INVITE_PREFIX + workspaceId), token);
}
