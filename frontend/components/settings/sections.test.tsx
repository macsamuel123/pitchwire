import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { MOCK_CONFIG } from "@/lib/mocks/data";
import { renderWithConfig } from "@/lib/test-utils";
import { SourcesSection, WebLanesSection } from "./sections";

describe("SourcesSection", () => {
  it("M7-C5: lists config.sources and marks sources without keys as not configured", () => {
    renderWithConfig(<SourcesSection />);
    const rows = screen.getAllByTestId("source-row");
    expect(rows.map((r) => r.textContent)).toEqual([
      "Adzunaconfigured",
      "TheirStacknot configured",
      "SerpApi (Google Jobs)configured",
      "JSearchnot configured",
    ]);
    expect(rows).toHaveLength(MOCK_CONFIG.sources.length);
  });
});

describe("WebLanesSection", () => {
  it("M60-C5: lists the lanes and says why Run now is off without a SerpApi key", async () => {
    vi.spyOn(api.scraper, "webLanes").mockResolvedValue({
      enabled: true,
      configured: false,
      schedule: "sun 20:00 UTC",
      lanes: [
        { key: "just_raised", label: "Just raised", engagement: "outreach" },
        { key: "analytics_contracts", label: "Analytics contracts", engagement: "contract" },
      ],
      last_run: null,
    });
    renderWithConfig(<WebLanesSection />);
    const rows = await screen.findAllByTestId("web-lane-row");
    expect(rows.map((r) => r.textContent)).toEqual(["Just raisedOutreach", "Analytics contractsContract"]);
    expect(screen.getByTestId("web-lanes-run")).toBeDisabled();
    expect(screen.getByTestId("web-lanes-note").textContent).toContain("Needs a SerpApi key");
  });

  it("M60-C5: Run now starts a run when the lanes can run", async () => {
    vi.spyOn(api.scraper, "webLanes").mockResolvedValue({
      enabled: true,
      configured: true,
      schedule: "sun 20:00 UTC",
      lanes: [{ key: "a", label: "A", engagement: "contract" }],
      last_run: null,
    });
    const start = vi.spyOn(api.scraper, "runWebLanes").mockResolvedValue({ run_id: 7 });
    renderWithConfig(<WebLanesSection />);
    await screen.findAllByTestId("web-lane-row");
    fireEvent.click(screen.getByTestId("web-lanes-run"));
    expect(await screen.findByText(/Started run 7/)).toBeInTheDocument();
    expect(start).toHaveBeenCalled();
  });
});
