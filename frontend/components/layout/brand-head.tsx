"use client";

import { useEffect } from "react";
import { useConfig } from "@/lib/use-config";
import { rgbTriplet } from "@/lib/signal-colors";

/**
 * Applies the brand (M34) to the page: the accent colour every primary button and active state
 * uses (through --accent-rgb), the browser tab title, and the favicon when there is a logo.
 */
export function BrandHead() {
  const { data: config } = useConfig();
  const brand = config?.brand;

  useEffect(() => {
    if (!brand) return;
    document.documentElement.style.setProperty("--accent-rgb", rgbTriplet(brand.accent_hex));
    document.title = brand.app_name;
    const existing = document.querySelector<HTMLLinkElement>("link[data-brand-icon]");
    if (brand.logo_url) {
      const link = existing ?? document.createElement("link");
      link.rel = "icon";
      link.href = brand.logo_url;
      link.setAttribute("data-brand-icon", "");
      if (!existing) document.head.appendChild(link);
    } else {
      existing?.remove();
    }
  }, [brand]);

  return null;
}
