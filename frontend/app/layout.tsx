import type { Metadata } from "next";
import localFont from "next/font/local";
import { Providers } from "./providers";
import { Workspace } from "./workspace";
import "./globals.css";

// Self-hosted from npm, so builds never depend on reaching Google Fonts.
const inter = localFont({
  src: "../node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2",
  weight: "100 900",
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Pitchwire",
  description: "Lead intelligence and pitch drafting for consultancies",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="font-sans min-h-screen bg-white">
        <Providers>
          <Workspace>{children}</Workspace>
        </Providers>
      </body>
    </html>
  );
}
