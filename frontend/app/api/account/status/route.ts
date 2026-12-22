/** Whether anyone has an account yet: the login page offers "create the owner account" only when not (M35). */
import { getAuth } from "@/lib/auth/server";
import { hasUsers } from "@/lib/auth/core";

export const dynamic = "force-dynamic";

export async function GET(): Promise<Response> {
  return Response.json({ has_users: await hasUsers(getAuth()) });
}
