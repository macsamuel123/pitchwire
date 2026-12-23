import { describe, expect, it } from "vitest";
import { legalOperator, privacySections, termsSections } from "./legal";

describe("legal pages (M43)", () => {
  it("M43-C2: the operator's name and contact fill the template, and the notice stays until reviewed", () => {
    const op = legalOperator({ LEGAL_OPERATOR_NAME: "Northwind Growth Ltd", LEGAL_CONTACT_EMAIL: "privacy@northwind.example" });
    expect(op.reviewed).toBe(false);
    const privacy = JSON.stringify(privacySections(op));
    const terms = JSON.stringify(termsSections(op));
    expect(privacy).toContain("Northwind Growth Ltd");
    expect(privacy).toContain("privacy@northwind.example");
    expect(terms).toContain("privacy@northwind.example");
    expect(legalOperator({ LEGAL_REVIEWED: "true" }).reviewed).toBe(true);
  });

  it("M43-C2: unset, the pages still read sensibly with no blanks", () => {
    const op = legalOperator({});
    for (const section of [...privacySections(op), ...termsSections(op)]) {
      for (const p of section.paragraphs) expect(p).not.toMatch(/undefined|\{|\}/);
    }
  });
});
