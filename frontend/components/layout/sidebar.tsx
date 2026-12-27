"use client";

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
import { cn } from "@/lib/utils";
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
    <aside data-testid="sidebar" className="fixed inset-y-0 left-0 w-56 bg-[#FAFAFA] border-r border-[#E8E8ED] hidden md:flex flex-col z-40">
      {/* Logo */}
      <div className="h-14 flex items-center gap-2.5 px-5 border-b border-[#E8E8ED]">
        {config ? (
          <BrandMark appName={config.brand.app_name} logoUrl={config.brand.logo_url} accent={config.brand.accent} size="sm" />
        ) : (
          <div className="h-7 w-7 rounded-lg bg-apple-divider flex-shrink-0" />
        )}
        <div className="min-w-0">
          <p className="text-[13px] font-semibold text-apple-ink leading-none truncate max-w-[9.5rem]" data-testid="product-name">
            {config?.brand.app_name ?? ""}
          </p>
          <p className="text-[10px] text-apple-subtext leading-none mt-0.5 truncate max-w-[9.5rem]" data-testid="company-name">
            {config?.company.name ?? ""}
          </p>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto py-5 px-3">
        {NAV_SECTIONS.map((section, idx) => (
          <div key={idx} className={cn("space-y-0.5", idx > 0 && "mt-5")}>
            {section.items.map(({ href, label, icon: Icon, badge: rawBadge }) => {
              const active = isActive(href);
              const badge = rawBadge === "replies" ? unread || null : rawBadge === "drafts" ? (drafts > 9 ? "9+" : drafts || null) : rawBadge;
              return (
                <Link
                  key={href}
                  href={href}
                  className={cn(
                    "flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm font-medium transition-all duration-150 ease-apple group",
                    active
                      ? "bg-apple-blue text-white shadow-apple-button"
                      : "text-apple-subtext hover:text-apple-ink hover:bg-white"
                  )}
                >
                  <Icon
                    className={cn(
                      "h-4 w-4 flex-shrink-0 transition-colors",
                      active ? "text-white" : "text-apple-subtext group-hover:text-apple-ink"
                    )}
                  />
                  <span className="flex-1 truncate">{label}</span>
                  {badge && !active && (
                    <span className="h-5 min-w-5 px-1.5 rounded-full bg-apple-blue text-white text-[10px] font-semibold flex items-center justify-center">
                      {badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      {/* Consultancy (from config) */}
      {config && (
        <div className="px-5 py-4 border-t border-[#E8E8ED]" data-testid="company-footer">
          <p className="text-[11px] font-semibold text-apple-ink truncate">{config.company.name}</p>
          <p className="text-[10px] text-apple-subtext leading-snug mt-0.5 line-clamp-2">{config.company.tagline}</p>
        </div>
      )}
      <AccountMenu />
    </aside>
  );
}
