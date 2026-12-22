/**
 * Sends anyone without a session cookie to /login (M35). This is only the redirect: the
 * proxy and the account routes check the session itself on the server.
 *
 * Mock mode (NEXT_PUBLIC_USE_MOCKS=1) has no backend and no accounts, so it is not gated;
 * the proxy still refuses every call without a session.
 */
import { NextRequest, NextResponse } from "next/server";
import { getSessionCookie } from "better-auth/cookies";

const PUBLIC_PAGES = ["/login"];

export function middleware(request: NextRequest): NextResponse {
  if (process.env.NEXT_PUBLIC_USE_MOCKS === "1") return NextResponse.next();
  const { pathname, search } = request.nextUrl;
  if (PUBLIC_PAGES.includes(pathname)) return NextResponse.next();
  if (getSessionCookie(request)) return NextResponse.next();
  const login = new URL("/login", request.url);
  if (pathname !== "/") login.searchParams.set("next", pathname + search);
  return NextResponse.redirect(login);
}

export const config = {
  // Pages only: API routes answer 401 themselves, and static files stay public.
  matcher: ["/((?!api/|_next/|favicon.ico|.*\\.(?:png|svg|ico|jpg|jpeg|webp|css|js|woff2?)$).*)"],
};
