// @vitest-environment node
import { execFileSync } from "node:child_process";
import path from "node:path";
import { describe, expect, it } from "vitest";

const REPO = path.resolve(__dirname, "../..");
// PLAN.md describes this very rule, so it is the one file allowed to name the variable.
const ALLOWED = new Set(["PLAN.md", "frontend/lib/no-public-api-url.test.ts"]);

describe("public backend URL", () => {
  it("M4-C3: no tracked file uses the old public API URL variable", () => {
    const name = ["NEXT", "PUBLIC", "API", "URL"].join("_");
    let output = "";
    try {
      output = execFileSync("git", ["grep", "-l", name], { cwd: REPO, encoding: "utf8" });
    } catch {
      output = ""; // git grep exits 1 when nothing matches
    }
    const files = output.split("\n").filter((f) => f && !ALLOWED.has(f));
    expect(files).toEqual([]);
  });
});
