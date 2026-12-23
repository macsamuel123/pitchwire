import { mkdirSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

/**
 * Two projects, run one at a time by `make e2e`:
 *
 * - `mock`: the frontend alone, with NEXT_PUBLIC_USE_MOCKS=1 (no backend).
 * - `live`: a fresh SQLite database migrated with `alembic upgrade head`, the backend on
 *   FAKE_PROVIDERS=true with an API token, and the frontend reaching it through its
 *   server-side proxy (BACKEND_URL and API_TOKEN are server-only).
 *
 * E2E_TARGET picks which servers to start. Running the projects one after the other lets them
 * share the frontend's build folder.
 */
const TARGET = process.env.E2E_TARGET === "live" ? "live" : "mock";

export const MOCK_PORT = 3100;
export const LIVE_PORT = 3200;
export const BACKEND_PORT = 8100;
export const BACKEND_URL = `http://localhost:${BACKEND_PORT}`;
// A throwaway token for e2e only. The live frontend passes it to the backend from the server.
export const E2E_API_TOKEN = "e2e-token-0123456789abcdef0123456789";
// Login (M35): a throwaway secret and a fresh SQLite auth database per run.
const E2E_AUTH_SECRET = "e2e-auth-secret-0123456789abcdef0123456789";
mkdirSync(`${process.cwd()}/e2e/.tmp`, { recursive: true });
const E2E_AUTH_DB = `${process.cwd()}/e2e/.tmp/auth-${Date.now()}.db`;
export const OWNER_STATE = "e2e/.auth/owner.json";

const frontend = (port: number, env: Record<string, string>) => ({
  command: `npm run build && npx next start -p ${port}`,
  url: `http://localhost:${port}`,
  env,
  timeout: 240_000,
  reuseExistingServer: false,
});

const webServer =
  TARGET === "mock"
    ? [frontend(MOCK_PORT, { NEXT_PUBLIC_USE_MOCKS: "1" })]
    : [
        {
          command: "sh e2e/start-backend.sh",
          url: `${BACKEND_URL}/health`,
          env: { BACKEND_PORT: String(BACKEND_PORT), API_TOKEN: E2E_API_TOKEN },
          timeout: 120_000,
          reuseExistingServer: false,
        },
        frontend(LIVE_PORT, {
          NEXT_PUBLIC_USE_MOCKS: "",
          BACKEND_URL,
          API_TOKEN: E2E_API_TOKEN,
          BETTER_AUTH_SECRET: E2E_AUTH_SECRET,
          BETTER_AUTH_URL: `http://localhost:${LIVE_PORT}`,
          AUTH_DATABASE_URL: `file:${E2E_AUTH_DB}`,
          // The tests sign in many times from one address; production keeps the limit on.
          AUTH_RATE_LIMIT: "off",
        }),
      ];

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: { trace: "retain-on-failure" },
  projects: [
    {
      name: "mock",
      testMatch: /(mock|modals)\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], baseURL: `http://localhost:${MOCK_PORT}` },
    },
    {
      // Creates the owner account once and saves its session for the live tests (M35).
      name: "live-setup",
      testMatch: /auth\.setup\.ts/,
      use: { ...devices["Desktop Chrome"], baseURL: `http://localhost:${LIVE_PORT}` },
    },
    {
      name: "live",
      testMatch: /live\.spec\.ts/,
      dependencies: ["live-setup"],
      use: { ...devices["Desktop Chrome"], baseURL: `http://localhost:${LIVE_PORT}`, storageState: OWNER_STATE },
    },
  ],
  webServer,
});
