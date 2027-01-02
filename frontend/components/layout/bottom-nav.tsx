"use client";

import { motion } from "framer-motion";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LayoutDashboard, ListFilter, Send, PenLine, Wallet, Radar } from "lucide-react";
import { cn } from "@/lib/utils";
import { useUnreadReplies } from "@/lib/use-unread-replies";
import { useDraftsToReview } from "@/lib/use-drafts-to-review";

const NAV_ITEMS = [
  { href: "/",             label: "Overview",  icon: LayoutDashboard },
  { href: "/signals",      label: "Signals",   icon: Radar },
  { href: "/leads",        label: "Pipeline",  icon: ListFilter,     badge: "drafts" as const },
  { href: "/outreach",     label: "Outreach",  icon: Send,           badge: "replies" as const },
  { href: "/content",      label: "Content",   icon: PenLine },
  { href: "/spend",        label: "Spend",     icon: Wallet },
];

export function BottomNav() {
  const pathname = usePathname();
  const unread = useUnreadReplies();
  const drafts = useDraftsToReview();

  const isActive = (href: string) =>
    href === "/" ? pathname === "/" : pathname.startsWith(href);

  return (
    <nav data-testid="bottom-nav" className="fixed bottom-0 inset-x-0 z-50 md:hidden bg-white/90 backdrop-blur-xl border-t border-[#E8E8ED] safe-area-bottom">
      <div className="flex items-stretch h-16 overflow-x-auto">
        {NAV_ITEMS.map(({ href, label, icon: Icon, badge: rawBadge }) => {
          const active = isActive(href);
          const badge = rawBadge === "replies" ? unread || null : rawBadge === "drafts" ? (drafts > 9 ? "9+" : drafts || null) : rawBadge;
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className="min-w-0 flex-1 flex flex-col items-center justify-center gap-0.5 relative"
            >
              {active && <motion.span layoutId="mobile-section" className="absolute inset-1 rounded-2xl bg-apple-blue/10" />}
              <div className="relative">
                <Icon
                  className={cn(
                    "h-[22px] w-[22px] transition-colors",
                    active ? "text-apple-blue" : "text-apple-subtext"
                  )}
                />
                {badge && !active && (
                  <span className="absolute -top-1 -right-1.5 h-4 w-4 rounded-full bg-apple-blue text-white text-[9px] font-bold flex items-center justify-center">
                    {badge}
                  </span>
                )}
              </div>
              <span className={cn(
                "relative text-[10px] font-medium transition-colors",
                active ? "text-apple-blue" : "text-apple-subtext"
              )}>
                {label}
              </span>
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
