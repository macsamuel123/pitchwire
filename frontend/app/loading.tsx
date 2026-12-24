/** Shown at once while a page loads (or compiles in dev), so a click never looks ignored. */
export default function Loading() {
  return (
    <div className="space-y-4" data-testid="page-loading" aria-busy="true" aria-label="Loading">
      <div className="h-7 w-56 animate-pulse rounded-lg bg-apple-divider/60" />
      <div className="apple-card h-40 animate-pulse" />
      <div className="apple-card h-64 animate-pulse" />
    </div>
  );
}
