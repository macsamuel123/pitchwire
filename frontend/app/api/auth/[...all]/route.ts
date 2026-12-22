/** Better Auth's endpoints (sign in, sign up, sign out, session) at /api/auth/* (M35). */
import { getAuth } from "@/lib/auth/server";

export const dynamic = "force-dynamic";

async function handle(request: Request): Promise<Response> {
  const current = getAuth();
  await current.ready();
  return current.auth.handler(request);
}

export const GET = handle;
export const POST = handle;
