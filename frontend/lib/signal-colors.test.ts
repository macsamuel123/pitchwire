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

describe("accent colours (M34)", () => {
  it("M34-C1: ACCENT_HEX matches the hex table in shared/color-tokens.json", async () => {
    const { ACCENT_HEX, rgbTriplet, accentHex } = await import("./signal-colors");
    const shared = JSON.parse(readFileSync(path.resolve(__dirname, "../../shared/color-tokens.json"), "utf8"));
    expect(ACCENT_HEX).toEqual(shared.hex);
    expect(Object.keys(ACCENT_HEX).sort()).toEqual([...TOKENS].sort());
    expect(rgbTriplet("#0071E3")).toBe("0 113 227");
    expect(rgbTriplet("nonsense")).toBe("0 113 227");
    expect(accentHex("unknown")).toBe("#0071E3");
  });
});
