import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MOCK_CONFIG } from "@/lib/mocks/data";
import { renderWithConfig } from "@/lib/test-utils";
import { SourcesSection } from "./sections";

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
