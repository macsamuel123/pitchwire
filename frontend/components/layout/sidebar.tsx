"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  ListFilter,
  Send,
  BookOpen,
  ShieldAlert,
  Settings,
  Wallet,
  Zap,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV_SECTIONS = [
  {
    items: [
      { href: "/",            label: "Overview",       icon: LayoutDashboard },
      { href: "/leads",       label: "Lead Pipeline",  icon: ListFilter,  badge: 3 },
      { href: "/outreach",    label: "Outreach",       icon: Send,        badge: 1 },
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

  const isActive = (href: string) =>
    href === "/" ? pathname === "/" : pathname.startsWith(href);

  return (
    <aside data-testid="sidebar" className="fixed inset-y-0 left-0 w-56 bg-[#FAFAFA] border-r border-[#E8E8ED] hidden md:flex flex-col z-40">
      {/* Logo */}
      <div className="h-14 flex items-center gap-2.5 px-5 border-b border-[#E8E8ED]">
        <div className="h-7 w-7 rounded-lg bg-apple-blue flex items-center justify-center shadow-apple-button flex-shrink-0">
          <Zap className="h-4 w-4 text-white fill-white" />
        </div>
        <div>
          <p className="text-[13px] font-semibold text-apple-ink leading-none">SignalHunter</p>
          <p className="text-[10px] text-apple-subtext leading-none mt-0.5">by Curate Analytics</p>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto py-5 px-3">
        {NAV_SECTIONS.map((section, idx) => (
          <div key={idx} className={cn("space-y-0.5", idx > 0 && "mt-5")}>
            {section.items.map(({ href, label, icon: Icon, badge }) => {
              const active = isActive(href);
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
    </aside>
  );
}
