// @vitest-environment node
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const REPO = path.resolve(__dirname, "../..");

function gitGrep(args: string[]): string[] {
  try {
    return execFileSync("git", ["grep", "-l", ...args], { cwd: REPO, encoding: "utf8" })
      .split("\n")
      .filter(Boolean);
  } catch {
    return []; // git grep exits 1 when nothing matches
  }
}

describe("rename and removals", () => {
  it("M7-C7: no tracked file under frontend/ or backend/ contains the old product name", () => {
    const oldName = ["Signal", "Hunter"].join("");
    expect(gitGrep([oldName, "--", "frontend", "backend"])).toEqual([]);
  });

  it("M7-C7: package.json is named for Pitchwire", () => {
    const pkg = JSON.parse(readFileSync(path.join(REPO, "frontend/package.json"), "utf8"));
    expect(pkg.name).toBe("pitchwire-frontend");
  });

  it("M7-C8: the frontend no longer references removed integrations", () => {
    const terms = ["gamma", "onedrive", "msgraph", "pptx", "heygen"];
    const pattern = terms.join("\\|");
    const hits = gitGrep([
      "-i",
      pattern,
      "--",
      "frontend/app",
      "frontend/components",
      "frontend/lib",
      ":!frontend/lib/repo-grep.test.ts",
    ]);
    expect(hits).toEqual([]);
    // M29 (owner decision in PLAN.md) brings back one narrated video per approved blog post.
    // "video" may appear only in the files that build that feature.
    const videoHits = gitGrep([
      "-i",
      "video",
      "--",
      "frontend/app",
      "frontend/components",
      "frontend/lib",
      ":!frontend/lib/repo-grep.test.ts",
      ":!frontend/components/content/media-panel.tsx",
      ":!frontend/lib/api.ts",
      ":!frontend/lib/api.test.ts",
      ":!frontend/lib/types.ts",
      ":!frontend/lib/mocks/api.ts",
      ":!frontend/lib/mocks/data.ts",
      // M37: the landing page describes the M29 narrated videos.
      ":!frontend/app/welcome/page.tsx",
    ]);
    expect(videoHits).toEqual([]);
  });

  it("M7-C8: the deck call still asks for the claude provider", () => {
    const api = readFileSync(path.join(REPO, "frontend/lib/api.ts"), "utf8");
    expect(api).toContain('JSON.stringify({ provider: "claude" })');
  });
});
