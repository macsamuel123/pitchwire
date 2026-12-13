// @vitest-environment node
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { SIGNAL_COLORS, signalColor } from "./signal-colors";

const TOKENS: string[] = JSON.parse(
  readFileSync(path.resolve(__dirname, "../../shared/color-tokens.json"), "utf8"),
).tokens;

describe("signal colours", () => {
  it("M7-C4: every colour token in shared/color-tokens.json has full class strings", () => {
    for (const token of TOKENS) {
      expect(SIGNAL_COLORS, token).toHaveProperty(token);
      expect(SIGNAL_COLORS[token].badge).toMatch(/^bg-\S+ text-\S+/);
      expect(SIGNAL_COLORS[token].bar).toMatch(/^bg-\S+-500$/);
    }
  });

  it("falls back to slate for an unknown token", () => {
    expect(signalColor("neon")).toBe(SIGNAL_COLORS.slate);
  });
});
