"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useSettings } from "@/lib/use-settings";

const OUTSIDE_SETUP = ["/setup", "/login", "/welcome", "/privacy", "/terms"];

/**
 * Until the setup wizard is finished, every page sends the signed-in owner to /setup (M36),
 * so a new deployment never runs on the demo company's details by accident.
 */
export function FirstRunGuard() {
  const pathname = usePathname();
  const router = useRouter();
  const { data } = useSettings();
  const needsSetup = data?.setup_complete === false && !OUTSIDE_SETUP.includes(pathname);

  useEffect(() => {
    if (needsSetup) router.replace("/setup");
  }, [needsSetup, router]);

  return null;
}
