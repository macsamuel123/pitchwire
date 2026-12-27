import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { renderWithConfig } from "@/lib/test-utils";
import { RepliesPanel } from "./replies-panel";

describe("RepliesPanel", () => {
  it("M57-C3: checking with no mailbox set up says so instead of reporting 0 messages", async () => {
    vi.spyOn(api.outreach, "replies").mockResolvedValue([]);
    vi.spyOn(api.outreach, "pollInbox").mockResolvedValue({
      fetched: 0,
      matched: 0,
      unmatched: 0,
      configured: false,
    });
    renderWithConfig(<RepliesPanel />);
    fireEvent.click(screen.getByTestId("poll-inbox"));
    const result = await screen.findByTestId("poll-result");
    expect(result.textContent).toContain("No mailbox is set up");
    expect(screen.getByRole("link", { name: /Settings → Connections/ })).toHaveAttribute(
      "href",
      "/settings#connections",
    );
  });
});
