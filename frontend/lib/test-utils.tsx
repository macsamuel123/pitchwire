import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MOCK_CONFIG } from "./mocks/data";
import { queryKeys } from "./query-keys";
import type { PublicConfig } from "./types";

/** Render with a QueryClient whose config query is already filled (no fetch). */
export function renderWithConfig(ui: ReactElement, config: PublicConfig = MOCK_CONFIG) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  client.setQueryData(queryKeys.config, config);
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}
