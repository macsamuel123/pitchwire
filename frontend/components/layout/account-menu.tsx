"use client";

import { LogOut } from "lucide-react";
import { authClient } from "@/lib/auth/client";

const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

/** Who is signed in, with Sign out (M35). Mock mode has no accounts, so it shows nothing. */
export function AccountMenu() {
  if (USE_MOCKS) return null;
  return <SignedIn />;
}

function SignedIn() {
  const { data } = authClient.useSession();
  if (!data?.user) return null;
  return (
    <div className="flex items-center gap-2 px-5 py-3 border-t border-[#E8E8ED]" data-testid="account-menu">
      <div className="min-w-0 flex-1">
        <p className="text-[11px] font-medium text-apple-ink truncate">{data.user.name}</p>
        <p className="text-[10px] text-apple-subtext truncate">{data.user.email}</p>
      </div>
      <button
        type="button"
        aria-label="Sign out"
        title="Sign out"
        data-testid="sign-out"
        onClick={async () => {
          await authClient.signOut();
          window.location.assign("/login");
        }}
        className="rounded-lg p-1.5 text-apple-subtext hover:bg-apple-bg hover:text-apple-ink"
      >
        <LogOut className="h-4 w-4" />
      </button>
    </div>
  );
}
