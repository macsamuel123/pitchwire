import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { Providers } from "./providers";
import { Sidebar } from "@/components/layout/sidebar";
import { BottomNav } from "@/components/layout/bottom-nav";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "SignalHunter",
  description: "Microsoft-stack SMB lead intelligence and pitch management",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="font-sans min-h-screen bg-white">
        <Providers>
          <Sidebar />
          <BottomNav />
          <main className="md:ml-56 min-h-screen bg-white">
            <div className="mx-auto max-w-6xl px-4 py-6 pb-24 md:px-10 md:py-10 md:pb-10">
              {children}
            </div>
          </main>
        </Providers>
      </body>
    </html>
  );
}
