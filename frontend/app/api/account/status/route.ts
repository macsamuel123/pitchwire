/**
 * What the login page needs to know (M35, M42): whether anyone has an account yet (it offers
 * "create the owner account" only when not), whether anyone may sign up, whether email must be
 * confirmed, and whether "Continue with Google" is available.
 */
import { getAuth } from "@/lib/auth/server";
import { hasUsers } from "@/lib/auth/core";

export const dynamic = "force-dynamic";

export async function GET(): Promise<Response> {
  const instance = getAuth();
  return Response.json({
    has_users: await hasUsers(instance),
    open_signup: Boolean(instance.settings.openSignup),
    verify_email: Boolean(instance.settings.sendEmail),
    google: Boolean(instance.settings.google),
  });
}
