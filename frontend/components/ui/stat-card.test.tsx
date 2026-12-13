import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatCard } from "./stat-card";

describe("StatCard (M1-C8)", () => {
  it("renders its label and value", () => {
    render(<StatCard label="Drafts waiting" value={12} />);
    expect(screen.getByText("Drafts waiting")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
  });
});
