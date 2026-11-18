"use client";

import { cn } from "@/lib/utils";
import { type ButtonHTMLAttributes, forwardRef } from "react";

interface AppleButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "danger" | "ghost";
  size?: "sm" | "md";
}

const variantStyles = {
  primary:   "bg-apple-blue text-white hover:bg-apple-blue-hover shadow-apple-button active:scale-[0.97]",
  secondary: "bg-[#F5F5F7] text-apple-ink border border-[#E8E8ED] hover:bg-[#E8E8ED] active:scale-[0.97]",
  danger:    "bg-apple-red/10 text-apple-red hover:bg-apple-red/20 active:scale-[0.97]",
  ghost:     "bg-transparent text-apple-subtext hover:bg-[#F5F5F7] active:scale-[0.97]",
};

const sizeStyles = {
  sm: "px-4 py-1.5 text-sm",
  md: "px-5 py-2 text-[15px]",
};

export const AppleButton = forwardRef<HTMLButtonElement, AppleButtonProps>(
  ({ variant = "primary", size = "md", className, children, disabled, ...props }, ref) => {
    return (
      <button
        ref={ref}
        disabled={disabled}
        className={cn(
          "inline-flex items-center justify-center gap-2 rounded-apple-pill font-medium",
          "transition-all duration-150 ease-apple select-none",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-apple-blue focus-visible:ring-offset-2",
          "disabled:opacity-40 disabled:cursor-not-allowed disabled:active:scale-100",
          variantStyles[variant],
          sizeStyles[size],
          className
        )}
        {...props}
      >
        {children}
      </button>
    );
  }
);

AppleButton.displayName = "AppleButton";
