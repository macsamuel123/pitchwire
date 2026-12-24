import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { MOCK_GUARD_EVENTS, MOCK_SPEND } from "@/lib/mocks/data";
import SpendPage from "./page";

describe("Spend page", () => {
  afterEach(() => vi.restoreAllMocks());

  it("M5-C3: fetches through lib/api.ts and shows micros as dollars", async () => {
    const getSpend = vi.spyOn(api.spend, "get").mockResolvedValue(MOCK_SPEND);
    vi.spyOn(api.guard, "list").mockResolvedValue(MOCK_GUARD_EVENTS);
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

  it("M55-C1/C2: shows how calls were routed and what the security screen held", async () => {
    vi.spyOn(api.spend, "get").mockResolvedValue(MOCK_SPEND);
    vi.spyOn(api.guard, "list").mockResolvedValue(MOCK_GUARD_EVENTS);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <SpendPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByText("writes text a person sends")).toBeInTheDocument();
    expect(await screen.findByText("2 waiting for you")).toBeInTheDocument();
    expect(screen.getAllByTestId("guard-item")).toHaveLength(3);
  });
});
