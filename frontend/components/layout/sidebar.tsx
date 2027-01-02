"use client";

import { Studio } from "@/app/studio";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BrandMark } from "@/components/ui/brand-mark";
import { AccountMenu } from "@/components/layout/account-menu";
import {
  LayoutDashboard,
  ListFilter,
  Send,
  PenLine,
  BookOpen,
  ShieldAlert,
  Settings,
  Wallet, Radar } from "lucide-react";
import { motion } from "framer-motion";
import { useConfig } from "@/lib/use-config";
import { useUnreadReplies } from "@/lib/use-unread-replies";
import { useDraftsToReview } from "@/lib/use-drafts-to-review";

const NAV_SECTIONS = [
  {
    items: [
      { href: "/",            label: "Overview",       icon: LayoutDashboard },
      { href: "/signals",     label: "Signal Feed",    icon: Radar },
      { href: "/leads",       label: "Lead Pipeline",  icon: ListFilter,  badge: "drafts" as const },
      { href: "/outreach",    label: "Outreach",       icon: Send,        badge: "replies" as const },
      { href: "/content",     label: "Content",        icon: PenLine },
    ],
  },
  {
    items: [
      { href: "/capabilities", label: "Capabilities", icon: BookOpen },
      { href: "/noise-gate",   label: "Noise Gate",   icon: ShieldAlert },
    ],
  },
  {
    items: [
      { href: "/spend",    label: "Spend",    icon: Wallet },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export function Sidebar() {
  const pathname = usePathname();
  const { data: config } = useConfig();
  const unread = useUnreadReplies();
  const drafts = useDraftsToReview();

  const isActive = (href: string) =>
    href === "/" ? pathname === "/" : pathname.startsWith(href);

  return (
    <aside data-testid="sidebar" className="pw-bar">
      <div className="pw-head">
        <Link href="/" className="pw-brand">
          {config && (config.brand.logo_url || config.brand.app_name !== "Pitchwire" ? (
            <BrandMark appName={config.brand.app_name} logoUrl={config.brand.logo_url} accent={config.brand.accent} size="sm" />
          ) : (
            <svg aria-hidden="true" viewBox="0 0 34 30" width="30" className="text-apple-blue">
              {[10,18,28,20,12,19,10].map((h,i) => (
                <rect key={i} x={i*4.8} y={15-h/2} width="3.3" height={h} rx="2" fill="currentColor" />
              ))}
            </svg>
          ))}
          <span className="min-w-0">
            <span className="block truncate" data-testid="product-name">{config?.brand.app_name}</span>
            <span className="block truncate text-[11px] font-normal tracking-normal text-apple-subtext"
              title={config?.company.tagline} data-testid="company-name">{process.env.NEXT_PUBLIC_USE_MOCKS === "1" && "Demo · "}{config?.company.name}</span>
          </span>
        </Link>
        <nav aria-label="Workspace" className="pw-links">
          {NAV_SECTIONS.map(({ items }, section) => (
            <div key={section} className="flex items-center gap-1">
              {items.map(({ href, label, icon: Icon, badge }) => {
                const active = isActive(href);
                const count = badge === "drafts" ? drafts : badge === "replies" ? unread : 0;
                return (
                  <Link key={href} href={href} title={label} aria-label={label}
                    aria-current={active ? "page" : undefined}
                    className={active && section ? "bg-apple-blue text-white" : ""}>
                    {active && !section && (
                      <motion.span layoutId="active-section" className="absolute inset-0 rounded-full bg-apple-bg"
                        transition={{ type: "spring", stiffness: 400, damping: 35 }} />
                    )}
                    {section ? <Icon size={18} /> : <span className="relative">{label}</span>}
                    {!active && count > 0 && <span className="pw-count">{count > 9 ? "9+" : count}</span>}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <span data-testid="company-footer" className="sr-only">{config?.company.tagline}</span>
        <div className="flex items-center">
          <Link href="/capabilities" aria-label="Library" className="p-2 md:hidden"><BookOpen size={19} /></Link>
          <Link href="/settings" aria-label="Settings" className="p-2 md:hidden"><Settings size={19} /></Link>
          <Link href="/noise-gate" aria-label="Noise Gate" className="p-2 md:hidden"><ShieldAlert size={19} /></Link>
          <Studio />
          <AccountMenu />
        </div>
      </div>
    </aside>
  );
}
