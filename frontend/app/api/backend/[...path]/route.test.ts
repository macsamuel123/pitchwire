// @vitest-environment node
import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// M35: the proxy forwards only for a signed-in session. These tests control the session.
const session = vi.hoisted(() => ({ current: { user: { id: "u1" } } as unknown }));
vi.mock("@/lib/auth/server", () => ({ sessionFor: async () => session.current }));

import { GET, POST } from "./route";

const TOKEN = "proxy-test-token-0123456789abcdef0123";

describe("backend proxy", () => {
  beforeEach(() => {
    session.current = { user: { id: "u1" } };
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("M4-C3: forwards method, path, query and body, and adds the bearer header", async () => {
    vi.stubEnv("BACKEND_URL", "http://backend.internal:8000");
    vi.stubEnv("API_TOKEN", TOKEN);
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(Response.json({ ok: true }, { status: 201 }));

    const request = new NextRequest("http://localhost:3000/api/backend/leads/?status=DRAFT", {
      method: "POST",
      headers: { "content-type": "application/json", authorization: "Bearer from-browser" },
      body: JSON.stringify({ company_name: "Northwind Freight Example" }),
    });
    const response = await POST(request, { params: Promise.resolve({ path: ["leads"] }) });

    expect(response.status).toBe(201);
    expect(await response.json()).toEqual({ ok: true });
    const [url, init] = fetchSpy.mock.calls[0] as [URL, RequestInit];
    expect(url.toString()).toBe("http://backend.internal:8000/leads/?status=DRAFT");
    expect(init.method).toBe("POST");
    const headers = new Headers(init.headers);
    expect(headers.get("authorization")).toBe(`Bearer ${TOKEN}`);
    expect(headers.get("content-type")).toBe("application/json");
    expect(new TextDecoder().decode(init.body as ArrayBuffer)).toBe(
      JSON.stringify({ company_name: "Northwind Freight Example" }),
    );
  });

  it("passes the backend status through (401, 404) and sends no body on GET", async () => {
    vi.stubEnv("BACKEND_URL", "http://backend.internal:8000/");
    vi.stubEnv("API_TOKEN", TOKEN);
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(Response.json({ detail: "Not found" }, { status: 404 }));

    const request = new NextRequest("http://localhost:3000/api/backend/leads/99");
    const response = await GET(request, { params: Promise.resolve({ path: ["leads", "99"] }) });

    expect(response.status).toBe(404);
    const [url, init] = fetchSpy.mock.calls[0] as [URL, RequestInit];
    expect(url.toString()).toBe("http://backend.internal:8000/leads/99");
    expect(init.body).toBeUndefined();
  });

  it("M56-C9: passes a deck's sandbox policy through to the browser", async () => {
    vi.stubEnv("BACKEND_URL", "http://backend.internal:8000");
    vi.stubEnv("API_TOKEN", TOKEN);
    const policy = "sandbox allow-scripts; default-src 'none'; connect-src 'none'";
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response("<p>deck</p>", {
        headers: {
          "content-type": "text/html",
          "content-security-policy": policy,
          "x-content-type-options": "nosniff",
          "set-cookie": "a=b",
        },
      }),
    );

    const request = new NextRequest("http://localhost:3000/api/backend/static/decks/d.html");
    const path = ["static", "decks", "d.html"];
    const response = await GET(request, { params: Promise.resolve({ path }) });

    expect(response.headers.get("content-security-policy")).toBe(policy);
    expect(response.headers.get("x-content-type-options")).toBe("nosniff");
    expect(response.headers.get("set-cookie")).toBeNull();
  });

  it("refuses to proxy when the server is not configured", async () => {
    vi.stubEnv("BACKEND_URL", "");
    vi.stubEnv("API_TOKEN", "");
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const response = await GET(new NextRequest("http://localhost:3000/api/backend/leads/"), {
      params: Promise.resolve({ path: ["leads"] }),
    });
    expect(response.status).toBe(500);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("M35-C2: without a session it answers 401 and never calls the backend", async () => {
    vi.stubEnv("BACKEND_URL", "http://backend.internal:8000");
    vi.stubEnv("API_TOKEN", TOKEN);
    session.current = null;
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const request = new NextRequest("http://localhost:3000/api/backend/leads/");
    const response = await GET(request, { params: Promise.resolve({ path: ["leads"] }) });
    expect(response.status).toBe(401);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("M42-C2: sends the signed-in account's workspace, never one from the browser", async () => {
    vi.stubEnv("BACKEND_URL", "http://backend.internal:8000");
    vi.stubEnv("API_TOKEN", TOKEN);
    session.current = { user: { id: "u2", workspaceId: 7 } };
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(Response.json([]));
    const request = new NextRequest("http://localhost:3000/api/backend/leads/", {
      headers: { "x-workspace-id": "1" },
    });
    await GET(request, { params: Promise.resolve({ path: ["leads"] }) });
    const [, init] = fetchSpy.mock.calls[0] as [URL, RequestInit];
    expect(new Headers(init.headers).get("x-workspace-id")).toBe("7");
  });

  it("M42-C2: accounts from before workspaces reach workspace 1", async () => {
    vi.stubEnv("BACKEND_URL", "http://backend.internal:8000");
    vi.stubEnv("API_TOKEN", TOKEN);
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(Response.json([]));
    await GET(new NextRequest("http://localhost:3000/api/backend/leads/"), {
      params: Promise.resolve({ path: ["leads"] }),
    });
    const [, init] = fetchSpy.mock.calls[0] as [URL, RequestInit];
    expect(new Headers(init.headers).get("x-workspace-id")).toBe("1");
  });

  it("M42-C1: never forwards admin paths (creating workspaces is for the server alone)", async () => {
    vi.stubEnv("BACKEND_URL", "http://backend.internal:8000");
    vi.stubEnv("API_TOKEN", TOKEN);
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const response = await POST(
      new NextRequest("http://localhost:3000/api/backend/admin/workspaces", { method: "POST", body: "{}" }),
      { params: Promise.resolve({ path: ["admin", "workspaces"] }) },
    );
    expect(response.status).toBe(404);
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
