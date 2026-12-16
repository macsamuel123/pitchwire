import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderWithConfig } from "@/lib/test-utils";
import { SignalBadge } from "./signal-badge";

describe("SignalBadge", () => {
  it("M7-C3: shows the label and colour from config for a known key", () => {
    renderWithConfig(<SignalBadge category="WAREHOUSE_ANALYTICS" />);
    const badge = screen.getByTestId("signal-badge");
    expect(badge).toHaveTextContent("Warehouse analytics");
    expect(badge.className).toContain("bg-teal-50");
  });

  it("M7-C3: shows the fallback category for an unknown key", () => {
    renderWithConfig(<SignalBadge category="SOMETHING_NEW" />);
    const badge = screen.getByTestId("signal-badge");
    expect(badge).toHaveTextContent("General operations");
    expect(badge.className).toContain("bg-slate-100");
  });

  it("M12-C1: shows the fallback category for a lead with no signal", () => {
    renderWithConfig(<SignalBadge category={null} />);
    expect(screen.getByTestId("signal-badge")).toHaveTextContent("General operations");
  });
});
