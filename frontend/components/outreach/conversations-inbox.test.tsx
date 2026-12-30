import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { MOCK_CONVERSATIONS } from "@/lib/mocks/conversations";
import { renderWithConfig } from "@/lib/test-utils";
import { ConversationsInbox } from "./conversations-inbox";

describe("ConversationsInbox", () => {
  it("M61-C1: shows active conversations, their stage, and how many replies await approval", async () => {
    vi.spyOn(api.conversations, "list").mockResolvedValue(MOCK_CONVERSATIONS);
    renderWithConfig(<ConversationsInbox />);
    const rows = await screen.findAllByTestId("conversation-row");
    // active filter hides won and no_reply
    expect(rows.map((r) => r.getAttribute("data-stage"))).toEqual([
      "replied",
      "meeting_booked",
      "in_conversation",
      "sent",
    ]);
    expect(screen.getByTestId("replies-waiting").textContent).toContain("2 replies to approve");
  });

  it("M61-C1: the All filter also shows won and archived no-reply", async () => {
    vi.spyOn(api.conversations, "list").mockResolvedValue(MOCK_CONVERSATIONS);
    renderWithConfig(<ConversationsInbox />);
    await screen.findAllByTestId("conversation-row");
    fireEvent.click(screen.getByTestId("filter-all"));
    const stages = (await screen.findAllByTestId("conversation-row")).map((r) => r.getAttribute("data-stage"));
    expect(stages).toContain("won");
    expect(stages).toContain("no_reply");
  });

  it("M61-C2: opening a hot lead shows the drafted reply, editable, and approve sends it", async () => {
    vi.spyOn(api.conversations, "list").mockResolvedValue(MOCK_CONVERSATIONS);
    const approve = vi
      .spyOn(api.conversations, "approveReply")
      .mockResolvedValue(MOCK_CONVERSATIONS[0]);
    renderWithConfig(<ConversationsInbox />);
    const first = (await screen.findAllByTestId("conversation-row"))[0];
    fireEvent.click(first.querySelector('[data-testid="conversation-toggle"]')!);
    const box = await screen.findByTestId("reply-text");
    expect((box as HTMLTextAreaElement).value).toContain("Glad it landed");
    fireEvent.change(box, { target: { value: "Thursday works. Fortune" } });
    fireEvent.click(screen.getByTestId("approve-reply"));
    await waitFor(() => expect(approve).toHaveBeenCalledWith(101, "Thursday works. Fortune"));
  });

  it("M61-C3: a conversation with no draft shows stage controls instead of a reply box", async () => {
    vi.spyOn(api.conversations, "list").mockResolvedValue(MOCK_CONVERSATIONS);
    const setStage = vi.spyOn(api.conversations, "setStage").mockResolvedValue(MOCK_CONVERSATIONS[1]);
    renderWithConfig(<ConversationsInbox />);
    const booked = (await screen.findAllByTestId("conversation-row")).find(
      (r) => r.getAttribute("data-stage") === "meeting_booked",
    )!;
    fireEvent.click(booked.querySelector('[data-testid="conversation-toggle"]')!);
    expect(screen.queryByTestId("reply-draft")).toBeNull();
    fireEvent.click(screen.getByTestId("stage-won"));
    await waitFor(() => expect(setStage).toHaveBeenCalledWith(102, "won"));
  });
});
