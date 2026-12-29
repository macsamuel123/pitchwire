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

  it("M60-C5: a lead from a web search lane shows its engagement and source", () => {
    const draft = MOCK_LEADS.find((l) => l.status === "DRAFT")!;
    const lead = { ...draft, source: "web_search", engagement: "contract" as const, lane: "ai_contracts" };
    renderWithConfig(<LeadCard lead={lead} onApprove={() => {}} onReject={() => {}} />);
    expect(screen.getByTestId("engagement-chip").textContent).toBe("Contract");
    expect(screen.getByText("via Web search")).toBeInTheDocument();
  });

  it("M60-C5: other leads show no engagement chip", () => {
    const draft = MOCK_LEADS.find((l) => l.status === "DRAFT")!;
    renderWithConfig(<LeadCard lead={draft} onApprove={() => {}} onReject={() => {}} />);
    expect(screen.queryByTestId("engagement-chip")).toBeNull();
  });
});
