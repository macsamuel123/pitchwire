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
    <html lang="en" suppressHydrationWarning className={inter.variable}>
      <head><script dangerouslySetInnerHTML={{ __html: "try{document.documentElement.dataset.theme=localStorage.getItem('pw-mode')==='dark'?'dark':'light'}catch{}" }} /></head>
      <body className="font-sans min-h-screen bg-white">
        <Providers>
          <Workspace>{children}</Workspace>
        </Providers>
      </body>
    </html>
  );
}
