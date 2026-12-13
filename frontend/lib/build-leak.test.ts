// @vitest-environment node
import { execSync } from "node:child_process";
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const FRONTEND = path.resolve(__dirname, "..");
const SENTINEL = "sentinel-token-0123456789abcdef0123";

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = path.join(dir, name);
    return statSync(full).isDirectory() ? files(full) : [full];
  });
}

// Runs `next build`, so it only runs when asked: `make build` sets BUILD_LEAK_TEST=1.
describe.skipIf(!process.env.BUILD_LEAK_TEST)("client bundle", () => {
  it(
    "M4-C4: API_TOKEN never appears in the static client bundle",
    () => {
      execSync("npm run build", {
        cwd: FRONTEND,
        env: { ...process.env, API_TOKEN: SENTINEL, BACKEND_URL: "http://backend.internal" },
        stdio: "inherit",
      });
      const bundle = files(path.join(FRONTEND, ".next", "static"));
      expect(bundle.length).toBeGreaterThan(0);
      const leaks = bundle.filter((file) => readFileSync(file).includes(SENTINEL));
      expect(leaks).toEqual([]);
    },
    300_000,
  );
});
