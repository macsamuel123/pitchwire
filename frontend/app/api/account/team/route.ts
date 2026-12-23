/**
 * The team (M35): everyone can see who has access; only the owner adds or removes people.
 * Every call needs a signed-in session.
 */
import { NextRequest } from "next/server";
import { getAuth, sessionFor } from "@/lib/auth/server";
import { TeamError, addMember, listMembers, removeMember } from "@/lib/auth/core";

export const dynamic = "force-dynamic";

async function signedIn(request: NextRequest) {
  const session = await sessionFor(request.headers);
  return session?.user ?? null;
}

function error(e: unknown): Response {
  if (e instanceof TeamError) return Response.json({ detail: e.message }, { status: e.status });
  throw e;
}

export async function GET(request: NextRequest): Promise<Response> {
  const user = await signedIn(request);
  if (!user) return Response.json({ detail: "Sign in first" }, { status: 401 });
  const members = await listMembers(getAuth(), user.id);
  return Response.json({ me: user.id, members });
}

export async function POST(request: NextRequest): Promise<Response> {
  const user = await signedIn(request);
  if (!user) return Response.json({ detail: "Sign in first" }, { status: 401 });
  const body = (await request.json().catch(() => ({}))) as Record<string, unknown>;
  try {
    const member = await addMember(getAuth(), user.id, {
      name: String(body.name ?? ""),
      email: String(body.email ?? ""),
      password: String(body.password ?? ""),
    });
    return Response.json(member, { status: 201 });
  } catch (e) {
    return error(e);
  }
}

export async function DELETE(request: NextRequest): Promise<Response> {
  const user = await signedIn(request);
  if (!user) return Response.json({ detail: "Sign in first" }, { status: 401 });
  try {
    await removeMember(getAuth(), user.id, request.nextUrl.searchParams.get("id") ?? "");
    return new Response(null, { status: 204 });
  } catch (e) {
    return error(e);
  }
}
