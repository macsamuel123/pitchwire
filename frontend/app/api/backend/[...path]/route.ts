/**
 * Server-side proxy from the browser to the backend (M4).
 *
 * The browser calls /api/backend/<path>. This handler forwards the method, query string and
 * body to BACKEND_URL and adds `Authorization: Bearer <API_TOKEN>`. Both variables are read
 * on the server only, so the token never reaches the client bundle.
 *
 * From M35 a request is forwarded only with a signed-in session; otherwise it gets 401 and the
 * backend is never called.
 *
 * From M42 it also sends `X-Workspace-Id`, taken from the signed-in account and never from the
 * browser, so each person only ever reaches their own workspace. `admin/` paths (creating
 * workspaces at sign-up) are for the server alone and are never forwarded.
 */
import { NextRequest } from "next/server";
import { workspaceOf } from "@/lib/auth/core";
import { sessionFor } from "@/lib/auth/server";

export const dynamic = "force-dynamic";

const FORWARDED_REQUEST_HEADERS = ["content-type", "accept"];
const FORWARDED_RESPONSE_HEADERS = [
  "content-type",
  "content-disposition",
  "cache-control",
  // M56: decks are served sandboxed; the policy must reach the browser.
  "content-security-policy",
  "x-content-type-options",
  "referrer-policy",
];

// Next 15: route params arrive as a Promise.
type Context = { params: Promise<{ path: string[] }> };

async function proxy(request: NextRequest, context: Context): Promise<Response> {
  const { path } = await context.params;
  const session = await sessionFor(request.headers);
  if (!session) {
    return Response.json({ detail: "Sign in first" }, { status: 401 });
  }
  if (path[0] === "admin") {
    return Response.json({ detail: "Not Found" }, { status: 404 });
  }
  const backend = process.env.BACKEND_URL;
  const token = process.env.API_TOKEN;
  if (!backend || !token) {
    return Response.json({ detail: "Backend proxy is not configured" }, { status: 500 });
  }

  const target = new URL(`${backend.replace(/\/$/, "")}/${path.map(encodeURIComponent).join("/")}`);
  // FastAPI list routes end in a slash; keep the caller's trailing slash.
  if (request.nextUrl.pathname.endsWith("/")) target.pathname += "/";
  target.search = request.nextUrl.search;

  const headers = new Headers({
    Authorization: `Bearer ${token}`,
    "X-Workspace-Id": String(workspaceOf(session.user as { workspaceId?: unknown })),
  });
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  const hasBody = !["GET", "HEAD"].includes(request.method);
  const upstream = await fetch(target, {
    method: request.method,
    headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    cache: "no-store",
    redirect: "manual",
  });

  const responseHeaders = new Headers();
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
