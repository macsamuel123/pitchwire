/** Public Terms of Service for a hosted Pitchwire (M43). A template: see lib/legal.ts. */
import type { Metadata } from "next";
import { LegalPage } from "@/components/legal/legal-page";
import { legalOperator, termsSections } from "@/lib/legal";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Terms of Service · Pitchwire" };

export default function TermsPage() {
  const operator = legalOperator();
  return <LegalPage title="Terms of Service" sections={termsSections(operator)} operator={operator} testId="terms-page" />;
}
