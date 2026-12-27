import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { queryKeys } from "@/lib/query-keys";
import { BottomNav } from "./bottom-nav";

vi.mock("next/navigation", () => ({ usePathname: () => "/" }));

function renderWith(draft: number) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  client.setQueryData(queryKeys.leads.stats, { draft, approved: 0, rejected: 0, sent: 0, total: draft, filtered: 0 });
  client.setQueryData(["replies-unread"], { count: 0 });
  return render(
    <QueryClientProvider client={client}>
      <BottomNav />
    </QueryClientProvider>,
  );
}

describe("BottomNav", () => {
  it("M57-C1: the Pipeline badge counts drafts to review, and shows nothing at zero", () => {
    const { unmount } = renderWith(0);
    expect(screen.getByRole("link", { name: "Pipeline" }).textContent).toBe("Pipeline");
    unmount();
    renderWith(2);
    expect(screen.getByRole("link", { name: /Pipeline/ }).textContent).toBe("2Pipeline");
  });

  it("M57-C1: more than nine drafts shows 9+", () => {
    renderWith(14);
    expect(screen.getByRole("link", { name: /Pipeline/ }).textContent).toBe("9+Pipeline");
  });
});
