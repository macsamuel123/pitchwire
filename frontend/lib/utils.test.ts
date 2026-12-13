import { describe, expect, it } from "vitest";
import { formatMicros } from "./utils";

describe("formatMicros", () => {
  it("M5-C3: formats integer micros as dollars for display", () => {
    expect(formatMicros(1_234_567)).toBe("$1.23");
    expect(formatMicros(0)).toBe("$0.00");
    expect(formatMicros(10_000_000)).toBe("$10.00");
    expect(formatMicros(1_234_567_890)).toBe("$1,234.57");
    expect(formatMicros(5_850, 4)).toBe("$0.0059");
  });
});
