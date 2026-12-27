"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { queryKeys } from "./query-keys";

/** Drafts waiting for review, for the Pipeline badge in the nav (M57). */
export function useDraftsToReview(): number {
  const { data } = useQuery({
    queryKey: queryKeys.leads.stats,
    queryFn: api.leads.stats,
    refetchInterval: 60_000,
  });
  return data?.draft ?? 0;
}
