import { describe, expect, it } from "vitest";
import { inviteLink, inviteToken } from "./invite";

describe("invite links (M37)", () => {
  it("M37-C2: reads the token from a pasted link or a bare code", () => {
    const link = inviteLink("https://app.example/", "abc123");
    expect(link).toBe("https://app.example/login?invite=abc123");
    expect(inviteToken(link)).toBe("abc123");
    expect(inviteToken("  abc123 ")).toBe("abc123");
    expect(inviteToken("https://app.example/login?next=/x&invite=ff00")).toBe("ff00");
    expect(inviteToken("not a link!")).toBe("");
  });
});
