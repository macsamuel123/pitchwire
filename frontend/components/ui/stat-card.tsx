import { cn } from "@/lib/utils";

interface StatCardProps {
  label: string;
  value: number | string;
  color?: "default" | "blue" | "green" | "red" | "orange";
}

const colorMap = {
  default: "text-apple-ink",
  blue:    "text-apple-blue",
  green:   "text-apple-green",
  red:     "text-apple-red",
  orange:  "text-apple-orange",
};

export function StatCard({ label, value, color = "default" }: StatCardProps) {
  return (
    <div className="apple-card-flat px-5 py-5 flex flex-col gap-1.5">
      <span className={cn("text-3xl font-semibold tabular-nums leading-none", colorMap[color])}>
        {value}
      </span>
      <span className="text-xs text-apple-subtext">{label}</span>
    </div>
  );
}
