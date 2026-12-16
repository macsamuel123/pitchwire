"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { queryKeys } from "./query-keys";
import type { PublicConfig } from "./types";

/** The consultancy's public config. Fetched once per session through lib/api.ts. */
export function useConfig() {
  return useQuery({
    queryKey: queryKeys.config,
    queryFn: api.config.get,
    staleTime: Infinity,
  });
}

export interface ResolvedSignal {
  key: string;
  label: string;
  color: string;
}

/** The label and colour for a signal key; unknown keys resolve to the fallback category. */
export function resolveSignal(
  config: PublicConfig | undefined,
  storedKey: string | null | undefined,
): ResolvedSignal {
  // Missing and unknown keys both render as the config's fallback category (M12-C1).
  const key = storedKey ?? config?.fallback_signal ?? "";
  if (!config) return { key, label: key.replaceAll("_", " ").toLowerCase(), color: "slate" };
  const exact = config.signals.find((s) => s.key === key);
  if (exact) return exact;
  const fallback = config.signals.find((s) => s.key === config.fallback_signal);
  return fallback ?? { key, label: key, color: "slate" };
}
