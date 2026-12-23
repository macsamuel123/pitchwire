// @vitest-environment node
import { describe, expect, it } from "vitest";
import {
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
  type AuthDatabase,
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

    const members = await listMembers(instance);
    expect(members.map((m) => [m.email, m.isOwner])).toEqual([[OWNER.email, true]]);
  });

  it("M35-C1: a short password is refused", async () => {
    const res = await browserSignUp(freshAuth(), { ...OWNER, password: "short" });
    expect(res.status).toBe(400);
  });

  it("M35-C1: only the owner adds and removes teammates, and the owner can't be removed", async () => {
    const instance = freshAuth();
    await browserSignUp(instance, OWNER);
    const [owner] = await listMembers(instance);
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
    expect((await listMembers(instance)).map((m) => m.email)).toEqual([OWNER.email]);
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
    const [owner] = await listMembers(instance);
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
    const members = await listMembers(instance);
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
    const teammate = (await listMembers(instance))[1];
    await expect(currentInvite(instance, teammate.id)).rejects.toThrow(/Only the owner/);
    await expect(createInvite(instance, teammate.id)).rejects.toThrow(/Only the owner/);
    const later = new Date(Date.now() + 8 * 24 * 60 * 60 * 1000);
    expect(inviteMatches({ value: invite.token, expiresAt: invite.expiresAt }, invite.token, later)).toBe(false);
  });
});
