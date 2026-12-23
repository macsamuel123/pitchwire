/** Public Privacy Policy for a hosted Pitchwire (M43). A template: see lib/legal.ts. */
import type { Metadata } from "next";
import { LegalPage } from "@/components/legal/legal-page";
import { legalOperator, privacySections } from "@/lib/legal";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Privacy Policy · Pitchwire" };

export default function PrivacyPage() {
  const operator = legalOperator();
  return <LegalPage title="Privacy Policy" sections={privacySections(operator)} operator={operator} testId="privacy-page" />;
}
