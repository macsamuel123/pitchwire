import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { MOCK_SPEND } from "@/lib/mocks/data";
import SpendPage from "./page";

describe("Spend page", () => {
  afterEach(() => vi.restoreAllMocks());

  it("M5-C3: fetches through lib/api.ts and shows micros as dollars", async () => {
    const getSpend = vi.spyOn(api.spend, "get").mockResolvedValue(MOCK_SPEND);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={client}>
        <SpendPage />
      </QueryClientProvider>,
    );

    expect(await screen.findByText("$0.41")).toBeInTheDocument(); // today: 412,350 micros
    expect(screen.getByText("$3.17")).toBeInTheDocument(); // week
    expect(screen.getByText("$9.59")).toBeInTheDocument(); // remaining today
    expect(screen.getByText("deck_html")).toBeInTheDocument();
    expect(screen.getByText("18 calls")).toBeInTheDocument();
    expect(getSpend).toHaveBeenCalledOnce();
    expect(client.getQueryCache().find({ queryKey: ["spend"] })).toBeDefined();
  });
});
