import { defineConfig, devices } from "@playwright/test";

/**
 * Two projects, run one at a time by `make e2e`:
 *
 * - `mock`: the frontend alone, with NEXT_PUBLIC_USE_MOCKS=1 (no backend).
 * - `live`: a fresh SQLite database migrated with `alembic upgrade head`, the backend on
 *   FAKE_PROVIDERS=true, and the frontend pointed at it.
 *
 * E2E_TARGET picks which servers to start. Running the projects one after the other lets them
 * share the frontend's build folder.
 */
const TARGET = process.env.E2E_TARGET === "live" ? "live" : "mock";

export const MOCK_PORT = 3100;
export const LIVE_PORT = 3200;
export const BACKEND_PORT = 8100;
export const BACKEND_URL = `http://localhost:${BACKEND_PORT}`;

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
          env: { BACKEND_PORT: String(BACKEND_PORT), FRONTEND_ORIGIN: `http://localhost:${LIVE_PORT}` },
          timeout: 120_000,
          reuseExistingServer: false,
        },
        frontend(LIVE_PORT, { NEXT_PUBLIC_USE_MOCKS: "", NEXT_PUBLIC_API_URL: BACKEND_URL }),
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
      testMatch: /mock\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], baseURL: `http://localhost:${MOCK_PORT}` },
    },
    {
      name: "live",
      testMatch: /live\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], baseURL: `http://localhost:${LIVE_PORT}` },
    },
  ],
  webServer,
});
