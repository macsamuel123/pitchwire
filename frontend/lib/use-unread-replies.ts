"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

/** Unread interested and referral replies, for the Outreach badge in the nav (M22-C6). */
export function useUnreadReplies(): number {
  const { data } = useQuery({
    queryKey: ["replies-unread"],
    queryFn: api.outreach.unreadReplies,
    refetchInterval: 60_000,
  });
  return data?.count ?? 0;
}
