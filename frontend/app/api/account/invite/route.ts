/** The workspace's invite link (M37). Owner only: see it, make a new one, or revoke it. */
import { NextRequest } from "next/server";
import { getAuth, sessionFor } from "@/lib/auth/server";
import { TeamError, createInvite, currentInvite, revokeInvite } from "@/lib/auth/core";

export const dynamic = "force-dynamic";

async function withOwner(request: NextRequest, run: (userId: string) => Promise<Response>): Promise<Response> {
  const session = await sessionFor(request.headers);
  if (!session?.user) return Response.json({ detail: "Sign in first" }, { status: 401 });
  try {
    return await run(session.user.id);
  } catch (e) {
    if (e instanceof TeamError) return Response.json({ detail: e.message }, { status: e.status });
    throw e;
  }
}

export async function GET(request: NextRequest): Promise<Response> {
  return withOwner(request, async (id) => Response.json({ invite: await currentInvite(getAuth(), id) }));
}

export async function POST(request: NextRequest): Promise<Response> {
  return withOwner(request, async (id) => Response.json({ invite: await createInvite(getAuth(), id) }, { status: 201 }));
}

export async function DELETE(request: NextRequest): Promise<Response> {
  return withOwner(request, async (id) => {
    await revokeInvite(getAuth(), id);
    return new Response(null, { status: 204 });
  });
}
