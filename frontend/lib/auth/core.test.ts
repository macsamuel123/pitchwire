// @vitest-environment node
import { describe, expect, it } from "vitest";
import {
  INVITE_COOKIE,
  INVITE_HEADER,
  SIGN_UP_CLOSED,
  addMember,
  createAuth,
  createInvite,
  currentInvite,
  hasUsers,
  inviteIsValid,
  inviteMatches,
  listMembers,
  removeMember,
  revokeInvite,
  workspaceOf,
  type AuthDatabase,
  type AuthSettings,
  type Email,
} from "./core";

const BASE = "http://localhost:3000";
const SECRET = "test-secret-0123456789abcdef0123456789abcdef";

function freshAuth() {
  const sqlite = process.getBuiltinModule("node:sqlite") as { DatabaseSync: new (p: string) => unknown };
  return createAuth(new sqlite.DatabaseSync(":memory:") as AuthDatabase, SECRET, { baseURL: BASE, rateLimit: false });
}

async function browserSignUp(instance: ReturnType<typeof freshAuth>, body: Record<string, string>) {
  await instance.ready();
  return instance.auth.handler(
    new Request(`${BASE}/api/auth/sign-up/email`, {
      method: "POST",
      headers: { "content-type": "application/json", origin: BASE },
      body: JSON.stringify(body),
    }),
  );
}

async function firstUserId(instance: ReturnType<typeof freshAuth>): Promise<string> {
  const ctx = await instance.auth.$context;
  const [user] = await ctx.internalAdapter.listUsers(1, 0, { field: "createdAt", direction: "asc" });
  return user.id;
}

const OWNER = { name: "Maya Okafor", email: "maya@harborline.example", password: "correct-horse-1" };

describe("login (M35)", () => {
  it("M35-C1: the first sign-up becomes the owner and sign-up then closes", async () => {
    const instance = freshAuth();
    expect(await hasUsers(instance)).toBe(false);
    const first = await browserSignUp(instance, OWNER);
    expect(first.status).toBe(200);
    expect(first.headers.get("set-cookie")).toContain("session_token");

    const second = await browserSignUp(instance, { name: "Eve", email: "eve@elsewhere.example", password: "another-pass-1" });
    expect(second.status).toBe(403);
    expect(await second.text()).toContain(SIGN_UP_CLOSED);

    const members = await listMembers(instance, await firstUserId(instance));
    expect(members.map((m) => [m.email, m.isOwner])).toEqual([[OWNER.email, true]]);
  });

  it("M35-C1: a short password is refused", async () => {
    const res = await browserSignUp(freshAuth(), { ...OWNER, password: "short" });
    expect(res.status).toBe(400);
  });

  it("M35-C1: only the owner adds and removes teammates, and the owner can't be removed", async () => {
    const instance = freshAuth();
    await browserSignUp(instance, OWNER);
    const [owner] = await listMembers(instance, await firstUserId(instance));
    const theo = await addMember(instance, owner.id, { name: "Theo Lam", email: "Theo@Harborline.example", password: "starting-pass-1" });
    expect(theo.email).toBe("theo@harborline.example");
    await expect(addMember(instance, owner.id, { name: "Theo", email: "theo@harborline.example", password: "starting-pass-1" })).rejects.toThrow(/already/);
    await expect(addMember(instance, theo.id, { name: "X", email: "x@x.example", password: "starting-pass-1" })).rejects.toThrow(/Only the owner/);
    await expect(removeMember(instance, theo.id, owner.id)).rejects.toThrow(/Only the owner/);
    await expect(removeMember(instance, owner.id, owner.id)).rejects.toThrow(/can't be removed/);

    // Theo can sign in with the starting password; removing him ends his session.
    const signIn = await instance.auth.api.signInEmail({ body: { email: theo.email, password: "starting-pass-1" } });
    expect(signIn.token).toBeTruthy();
    await removeMember(instance, owner.id, theo.id);
    expect((await listMembers(instance, owner.id)).map((m) => m.email)).toEqual([OWNER.email]);
    const ctx = await instance.auth.$context;
    expect(await ctx.internalAdapter.listSessions(theo.id)).toEqual([]);
  });

  it("M35-C2: a request without a session cookie has no session", async () => {
    const instance = freshAuth();
    await instance.ready();
    expect(await instance.auth.api.getSession({ headers: new Headers() })).toBeNull();
  });
});

describe("sign-in limit (M35)", () => {
  it("M35-C1: repeated sign-ins from one address are slowed down by default", async () => {
    const sqlite = process.getBuiltinModule("node:sqlite") as { DatabaseSync: new (p: string) => unknown };
    const instance = createAuth(new sqlite.DatabaseSync(":memory:") as AuthDatabase, SECRET, { baseURL: BASE });
    await browserSignUp(instance, OWNER);
    const statuses: number[] = [];
    for (let i = 0; i < 6; i++) {
      const res = await instance.auth.handler(
        new Request(`${BASE}/api/auth/sign-in/email`, {
          method: "POST",
          headers: { "content-type": "application/json", origin: BASE, "x-forwarded-for": "203.0.113.9" },
          body: JSON.stringify({ email: OWNER.email, password: "wrong-password-1" }),
        }),
      );
      statuses.push(res.status);
    }
    expect(statuses).toContain(429);
  });
});

describe("invite links (M37)", () => {
  async function owned() {
    const instance = freshAuth();
    await browserSignUp(instance, OWNER);
    const [owner] = await listMembers(instance, await firstUserId(instance));
    return { instance, owner };
  }

  async function joinWith(instance: ReturnType<typeof freshAuth>, token: string, email: string) {
    await instance.ready();
    return instance.auth.handler(
      new Request(`${BASE}/api/auth/sign-up/email`, {
        method: "POST",
        headers: { "content-type": "application/json", origin: BASE, [INVITE_HEADER]: token },
        body: JSON.stringify({ name: "New Teammate", email, password: "a-good-password-1" }),
      }),
    );
  }

  it("M37-C2: anyone with the current invite link can create an account; without it they can't", async () => {
    const { instance, owner } = await owned();
    expect((await joinWith(instance, "", "a@x.example")).status).toBe(403);
    const invite = await createInvite(instance, owner.id);
    expect(await inviteIsValid(instance, invite.token)).toBe(true);
    expect((await joinWith(instance, "wrong-token", "b@x.example")).status).toBe(403);
    expect((await joinWith(instance, invite.token, "c@x.example")).status).toBe(200);
    expect((await joinWith(instance, invite.token, "d@x.example")).status).toBe(200);
    const members = await listMembers(instance, owner.id);
    expect(members.map((m) => m.isOwner)).toEqual([true, false, false]);
  });

  it("M37-C2: a new link replaces the old one, and revoking stops it", async () => {
    const { instance, owner } = await owned();
    const first = await createInvite(instance, owner.id);
    const second = await createInvite(instance, owner.id);
    expect(first.token).not.toBe(second.token);
    expect(await inviteIsValid(instance, first.token)).toBe(false);
    expect((await currentInvite(instance, owner.id))?.token).toBe(second.token);
    await revokeInvite(instance, owner.id);
    expect(await inviteIsValid(instance, second.token)).toBe(false);
    expect((await joinWith(instance, second.token, "e@x.example")).status).toBe(403);
  });

  it("M37-C2: only the owner can see or make the link, and expired links fail", async () => {
    const { instance, owner } = await owned();
    const invite = await createInvite(instance, owner.id);
    await joinWith(instance, invite.token, "f@x.example");
    const teammate = (await listMembers(instance, owner.id))[1];
    await expect(currentInvite(instance, teammate.id)).rejects.toThrow(/Only the owner/);
    await expect(createInvite(instance, teammate.id)).rejects.toThrow(/Only the owner/);
    const later = new Date(Date.now() + 8 * 24 * 60 * 60 * 1000);
    expect(inviteMatches({ value: invite.token, expiresAt: invite.expiresAt }, invite.token, later)).toBe(false);
  });
});

describe("workspaces and open sign-up (M42)", () => {
  type Sqlite = { DatabaseSync: new (p: string) => unknown };

  function hosted(overrides: Partial<AuthSettings> = {}) {
    const sqlite = process.getBuiltinModule("node:sqlite") as Sqlite;
    const outbox: Email[] = [];
    let next = 1;
    const made: string[] = [];
    const instance = createAuth(new sqlite.DatabaseSync(":memory:") as AuthDatabase, SECRET, {
      baseURL: BASE,
      rateLimit: false,
      openSignup: true,
      createWorkspace: async (name) => {
        made.push(name);
        next += 1;
        return next;
      },
      sendEmail: async (email) => {
        outbox.push(email);
      },
      ...overrides,
    });
    return { instance, outbox, made };
  }

  async function signUpAndConfirm(h: ReturnType<typeof hosted>, body: Record<string, string>, headers: Record<string, string> = {}) {
    await h.instance.ready();
    const res = await h.instance.auth.handler(
      new Request(`${BASE}/api/auth/sign-up/email`, {
        method: "POST",
        headers: { "content-type": "application/json", origin: BASE, ...headers },
        body: JSON.stringify(body),
      }),
    );
    const email = h.outbox.find((e) => e.to === body.email.toLowerCase());
    return { res, email };
  }

  async function userByEmail(instance: ReturnType<typeof freshAuth>, email: string) {
    const ctx = await instance.auth.$context;
    return (await ctx.internalAdapter.findUserByEmail(email))!.user as unknown as {
      id: string;
      workspaceId: number;
      workspaceRole: string;
      emailVerified: boolean;
    };
  }

  it("M42-C1: open sign-up gives each new account its own workspace, which it owns", async () => {
    const h = hosted();
    await signUpAndConfirm(h, OWNER);
    await signUpAndConfirm(h, { name: "Ada Obi", email: "ada@northwind.example", password: "a-good-password-1" });
    await signUpAndConfirm(h, { name: "Ben Cho", email: "ben@southwind.example", password: "a-good-password-1" });
    const [maya, ada, ben] = await Promise.all(
      [OWNER.email, "ada@northwind.example", "ben@southwind.example"].map((e) => userByEmail(h.instance, e)),
    );
    expect([maya.workspaceId, maya.workspaceRole]).toEqual([1, "owner"]);
    expect([ada.workspaceId, ada.workspaceRole]).toEqual([2, "owner"]);
    expect([ben.workspaceId, ben.workspaceRole]).toEqual([3, "owner"]);
    expect(h.made).toEqual(["Ada Obi", "Ben Cho"]);
    // Each owner sees only their own workspace's people.
    expect((await listMembers(h.instance, ada.id)).map((m) => m.email)).toEqual(["ada@northwind.example"]);
  });

  it("M42-C1: a new address must be confirmed by email before it can sign in", async () => {
    const h = hosted();
    const { res, email } = await signUpAndConfirm(h, OWNER);
    expect(res.status).toBe(200);
    expect(res.headers.get("set-cookie") ?? "").not.toContain("session_token=");
    expect(email?.subject).toContain("Confirm");
    await expect(h.instance.auth.api.signInEmail({ body: { email: OWNER.email, password: OWNER.password } })).rejects.toThrow();

    const url = email!.text.match(/https?:\/\/\S+/)![0];
    const confirmed = await h.instance.auth.handler(new Request(url));
    expect([200, 302]).toContain(confirmed.status);
    expect(confirmed.headers.get("set-cookie")).toContain("session_token");
    expect((await userByEmail(h.instance, OWNER.email)).emailVerified).toBe(true);
    const signIn = await h.instance.auth.api.signInEmail({ body: { email: OWNER.email, password: OWNER.password } });
    expect(signIn.token).toBeTruthy();
  });

  it("M42-C1: open sign-up is refused without a way to confirm emails", () => {
    expect(() => hosted({ sendEmail: undefined })).toThrow(/RESEND_API_KEY/);
  });

  it("M42-C3: an invite link joins that workspace, not a new one; links are per workspace", async () => {
    const h = hosted();
    await signUpAndConfirm(h, OWNER);
    await signUpAndConfirm(h, { name: "Ada Obi", email: "ada@northwind.example", password: "a-good-password-1" });
    const ada = await userByEmail(h.instance, "ada@northwind.example");
    const invite = await createInvite(h.instance, ada.id);
    expect(invite.token.endsWith("w2")).toBe(true);

    await signUpAndConfirm(h, { name: "Cy", email: "cy@northwind.example", password: "a-good-password-1" }, { [INVITE_HEADER]: invite.token });
    const cy = await userByEmail(h.instance, "cy@northwind.example");
    expect([cy.workspaceId, cy.workspaceRole]).toEqual([2, "member"]);
    expect(h.made).toEqual(["Ada Obi"]);

    // Workspace 1's owner neither sees Ada's link nor her team.
    const maya = await userByEmail(h.instance, OWNER.email);
    expect(await currentInvite(h.instance, maya.id)).toBeNull();
    expect((await listMembers(h.instance, maya.id)).map((m) => m.email)).toEqual([OWNER.email]);
    // Changing the workspace number in the token doesn't get anyone into workspace 1.
    expect(await inviteIsValid(h.instance, invite.token.replace(/w2$/, "w1"))).toBe(false);
  });

  it("M42-C3: the invite also works from a cookie (the Google sign-in path)", async () => {
    const h = hosted({ openSignup: false });
    await signUpAndConfirm(h, OWNER);
    const maya = await userByEmail(h.instance, OWNER.email);
    const invite = await createInvite(h.instance, maya.id);
    await signUpAndConfirm(h, { name: "Di", email: "di@harborline.example", password: "a-good-password-1" }, { cookie: `${INVITE_COOKIE}=${invite.token}` });
    expect((await userByEmail(h.instance, "di@harborline.example")).workspaceId).toBe(1);
  });

  it("M42-C3: with open sign-up off, sign-up without an invite is still refused", async () => {
    const h = hosted({ openSignup: false });
    await signUpAndConfirm(h, OWNER);
    const { res } = await signUpAndConfirm(h, { name: "Eve", email: "eve@x.example", password: "a-good-password-1" });
    expect(res.status).toBe(403);
    expect(h.made).toEqual([]);
  });

  it("M42-C3: a teammate the owner adds joins the owner's workspace and can sign in straight away", async () => {
    const h = hosted();
    await signUpAndConfirm(h, OWNER);
    await signUpAndConfirm(h, { name: "Ada Obi", email: "ada@northwind.example", password: "a-good-password-1" });
    const ada = await userByEmail(h.instance, "ada@northwind.example");
    await addMember(h.instance, ada.id, { name: "Gus", email: "gus@northwind.example", password: "starting-pass-1" });
    const gus = await userByEmail(h.instance, "gus@northwind.example");
    expect([gus.workspaceId, gus.workspaceRole, gus.emailVerified]).toEqual([2, "member", true]);
    expect(h.made).toEqual(["Ada Obi"]);
    await expect(removeMember(h.instance, ada.id, (await userByEmail(h.instance, OWNER.email)).id)).rejects.toThrow(/No such/);
  });

  it("M42-C2: accounts made before workspaces belong to workspace 1, the oldest as owner", async () => {
    const sqlite = process.getBuiltinModule("node:sqlite") as Sqlite;
    const db = new sqlite.DatabaseSync(":memory:") as AuthDatabase;
    const before = createAuth(db, SECRET, { baseURL: BASE, rateLimit: false });
    await before.ready();
    const ctx = await before.auth.$context;
    for (const [i, email] of ["old-owner@x.example", "old-mate@x.example"].entries()) {
      await ctx.adapter.create({
        model: "user",
        data: { name: email, email, emailVerified: true, createdAt: new Date(2026, 0, 1 + i), updatedAt: new Date() },
      });
    }
    const after = createAuth(db, SECRET, { baseURL: BASE, rateLimit: false });
    await after.ready();
    const owner = await userByEmail(after, "old-owner@x.example");
    const mate = await userByEmail(after, "old-mate@x.example");
    expect([owner.workspaceId, owner.workspaceRole]).toEqual([1, "owner"]);
    expect([mate.workspaceId, mate.workspaceRole]).toEqual([1, "member"]);
    expect(workspaceOf({})).toBe(1);
    expect(workspaceOf({ workspaceId: 4 })).toBe(4);
  });
});
