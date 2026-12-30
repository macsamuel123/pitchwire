import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { renderWithConfig } from "@/lib/test-utils";
import type { Lead, PublicConfig } from "@/lib/types";
import { EvalLabelCard } from "./eval-label-card";

const CONFIG = {
  signals: [
    { key: "WAREHOUSE_ANALYTICS", label: "Warehouse analytics", color: "teal" },
    { key: "DEMAND_FORECASTING", label: "Demand forecasting", color: "violet" },
  ],
  scoring: { tiers: [{ min_total: 0, label: "Early" }, { min_total: 50, label: "Developing" }] },
} as unknown as PublicConfig;

function lead(over: Partial<Lead> = {}): Lead {
  return {
    id: 7,
    company_name: "Northwind Cold Chain",
    signal_category: "WAREHOUSE_ANALYTICS",
    score: { tier: "Developing" },
    eval_label: null,
    ...over,
  } as unknown as Lead;
}

describe("EvalLabelCard", () => {
  it("M65-C1: defaults to the model's tier and signal, and saves the operator's label", async () => {
    const setEvalLabel = vi.spyOn(api.leads, "setEvalLabel").mockResolvedValue(lead());
    renderWithConfig(<EvalLabelCard lead={lead()} config={CONFIG} />);
    expect((screen.getByTestId("eval-tier") as HTMLSelectElement).value).toBe("Developing");
    expect((screen.getByTestId("eval-signal") as HTMLSelectElement).value).toBe("WAREHOUSE_ANALYTICS");

    fireEvent.change(screen.getByTestId("eval-tier"), { target: { value: "Early" } });
    fireEvent.change(screen.getByTestId("eval-signal"), { target: { value: "DEMAND_FORECASTING" } });
    fireEvent.click(screen.getByTestId("eval-save"));
    await waitFor(() =>
      expect(setEvalLabel).toHaveBeenCalledWith(7, {
        expected_tier: "Early",
        expected_signal: "DEMAND_FORECASTING",
      }),
    );
  });

  it("M65-C2: an already-labelled lead shows Labelled and disables save until changed", () => {
    renderWithConfig(
      <EvalLabelCard
        lead={lead({ eval_label: { expected_tier: "Early", expected_signal: "DEMAND_FORECASTING" } })}
        config={CONFIG}
      />,
    );
    expect(screen.getByTestId("eval-labelled")).toBeInTheDocument();
    expect(screen.getByTestId("eval-save")).toBeDisabled();
    fireEvent.change(screen.getByTestId("eval-tier"), { target: { value: "Developing" } });
    expect(screen.getByTestId("eval-save")).toBeEnabled();
  });
});
