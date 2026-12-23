import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: [
    "./pages/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./app/**/*.{ts,tsx}",
    // Colour tokens map to full class names in lib/signal-colors.ts; scan it so they are kept.
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    container: {
      center: true,
      padding: "2rem",
      screens: { "2xl": "1400px" },
    },
    extend: {
      colors: {
        // Apple color tokens
        apple: {
          bg: "#F5F5F7",
          ink: "#1D1D1F",
          subtext: "#6E6E73",
          // The brand accent (M34): set at runtime through --accent-rgb, Apple blue by default.
          blue: "rgb(var(--accent-rgb) / <alpha-value>)",
          "blue-hover": "rgb(var(--accent-rgb) / 0.88)",
          green: "#34C759",
          red: "#FF3B30",
          orange: "#FF9F0A",
          surface: "#FFFFFF",
          white: "#FFFFFF",
          divider: "#D2D2D7",
          border: "#E8E8ED",
        },
        border: "hsl(var(--border))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive))",
          foreground: "hsl(var(--destructive-foreground))",
        },
      },
      borderRadius: {
        "apple-card": "18px",
        "apple-input": "12px",
        "apple-pill": "9999px",
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
      boxShadow: {
        "apple-card": "0 2px 12px rgba(0,0,0,0.08), 0 1px 3px rgba(0,0,0,0.04)",
        "apple-card-hover": "0 8px 30px rgba(0,0,0,0.12), 0 2px 8px rgba(0,0,0,0.06)",
        "apple-button": "0 1px 3px rgb(var(--accent-rgb) / 0.4)",
      },
      transitionTimingFunction: {
        apple: "cubic-bezier(0.25, 0.46, 0.45, 0.94)",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "-apple-system", "BlinkMacSystemFont", "sans-serif"],
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};

export default config;
