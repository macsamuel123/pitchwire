/** Layout for the public Privacy Policy and Terms pages (M43). */
import Link from "next/link";
import { LEGAL_UPDATED, type LegalOperator, type LegalSection } from "@/lib/legal";

export function LegalPage({
  title,
  sections,
  operator,
  testId,
}: {
  title: string;
  sections: LegalSection[];
  operator: LegalOperator;
  testId: string;
}) {
  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-white text-apple-ink" data-testid={testId}>
      <header className="border-b border-apple-border/70">
        <div className="mx-auto flex h-14 max-w-3xl items-center gap-2 px-5">
          <Link href="/welcome" className="flex items-center gap-2">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-apple-blue text-xs font-semibold text-white">P</span>
            <span className="text-sm font-semibold">Pitchwire</span>
          </Link>
          <Link href="/login" className="ml-auto rounded-apple-pill px-3 py-1.5 text-sm hover:bg-apple-bg">
            Sign in
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-5 py-10">
        <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-2 text-sm text-apple-subtext">Last updated {LEGAL_UPDATED}</p>
        {!operator.reviewed && (
          <p
            className="mt-6 rounded-xl border border-apple-orange/40 bg-apple-orange/10 px-4 py-3 text-sm"
            data-testid="legal-template-notice"
          >
            This is a starting template, not legal advice. Whoever runs this service should have it reviewed
            before opening sign-up.
          </p>
        )}
        <div className="mt-8 space-y-8">
          {sections.map((section) => (
            <section key={section.heading} data-testid="legal-section">
              <h2 className="text-lg font-semibold">{section.heading}</h2>
              <div className="mt-2 space-y-3 text-[15px] leading-relaxed text-apple-ink/90">
                {section.paragraphs.map((p) => (
                  <p key={p}>{p}</p>
                ))}
              </div>
            </section>
          ))}
        </div>
        <p className="mt-12 flex gap-4 text-sm text-apple-subtext">
          <Link href="/privacy" className="hover:text-apple-ink">Privacy</Link>
          <Link href="/terms" className="hover:text-apple-ink">Terms</Link>
          <Link href="/welcome" className="hover:text-apple-ink">What is Pitchwire?</Link>
        </p>
      </main>
    </div>
  );
}
