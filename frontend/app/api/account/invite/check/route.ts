/** Public: whether an invite token is valid right now, so the sign-up page can say so (M37). */
import { NextRequest } from "next/server";
import { getAuth } from "@/lib/auth/server";
import { inviteIsValid } from "@/lib/auth/core";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest): Promise<Response> {
  const token = request.nextUrl.searchParams.get("token") ?? "";
  return Response.json({ valid: await inviteIsValid(getAuth(), token) });
}
