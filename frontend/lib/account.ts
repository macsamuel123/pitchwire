/**
 * The team and the signed-in account (M35). These call the Next.js app's own /api/account
 * routes (not the backend). Mock mode has no accounts, so it serves a fictional team.
 */
import type { Member } from "./auth/core";

export type { Member };

export interface Team {
  me: string;
  members: Member[];
}

const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

let mockTeam: Team = {
  me: "u1",
  members: [
    { id: "u1", name: "Maya Okafor", email: "maya@harborline.example", createdAt: "2026-12-01T09:00:00Z", isOwner: true },
    { id: "u2", name: "Theo Lam", email: "theo@harborline.example", createdAt: "2026-12-03T15:30:00Z", isOwner: false },
  ],
};

async function call<T>(init?: RequestInit, query = ""): Promise<T> {
  const res = await fetch(`/api/account/team${query}`, {
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    ...init,
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `${res.status}`);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export interface Invite {
  token: string;
  expiresAt: string;
}

let mockInvite: Invite | null = null;

async function inviteCall(method: string): Promise<Invite | null> {
  const res = await fetch("/api/account/invite", { method, cache: "no-store" });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `${res.status}`);
  }
  return res.status === 204 ? null : ((await res.json()) as { invite: Invite | null }).invite;
}

export const account = {
  /** The workspace's invite link (M37); owner only. */
  invite: async (): Promise<Invite | null> => (USE_MOCKS ? mockInvite : inviteCall("GET")),
  newInvite: async (): Promise<Invite | null> => {
    if (!USE_MOCKS) return inviteCall("POST");
    mockInvite = { token: "demo0invite0link", expiresAt: new Date(Date.now() + 7 * 864e5).toISOString() };
    return mockInvite;
  },
  revokeInvite: async (): Promise<void> => {
    if (USE_MOCKS) mockInvite = null;
    else await inviteCall("DELETE");
  },
  team: async (): Promise<Team> => (USE_MOCKS ? structuredClone(mockTeam) : call<Team>()),
  add: async (input: { name: string; email: string; password: string }): Promise<Member> => {
    if (!USE_MOCKS) return call<Member>({ method: "POST", body: JSON.stringify(input) });
    const member = { id: `u${Date.now()}`, name: input.name, email: input.email, createdAt: new Date().toISOString(), isOwner: false };
    mockTeam = { ...mockTeam, members: [...mockTeam.members, member] };
    return member;
  },
  remove: async (id: string): Promise<void> => {
    if (!USE_MOCKS) return call<void>({ method: "DELETE" }, `?id=${encodeURIComponent(id)}`);
    mockTeam = { ...mockTeam, members: mockTeam.members.filter((m) => m.id !== id) };
  },
};
