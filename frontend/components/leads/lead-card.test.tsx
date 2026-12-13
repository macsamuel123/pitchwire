import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MOCK_LEADS } from "@/lib/mocks/data";
import { renderWithConfig } from "@/lib/test-utils";
import { LeadCard } from "./lead-card";

describe("LeadCard", () => {
  it("M7-C5: the send button names the sender email from config", () => {
    const approved = MOCK_LEADS.find((l) => l.status === "APPROVED")!;
    renderWithConfig(<LeadCard lead={approved} onApprove={() => {}} onReject={() => {}} />);
    expect(screen.getByRole("button", { name: /Send from outreach@harborline\.example/ })).toBeInTheDocument();
  });
});
