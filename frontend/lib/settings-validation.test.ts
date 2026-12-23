import { describe, expect, it } from "vitest";
import { MOCK_SETTINGS } from "./mocks/data";
import {
  categoryKey,
  dimensionKey,
  validateBrand,
  validateCompany,
  validateCompanyProfile,
  validateScoring,
  validateTargeting,
  weightShares,
} from "./settings-validation";

const s = MOCK_SETTINGS;

describe("settings validation (M32-C4)", () => {
  it("M32-C4: the demo settings pass every check", () => {
    expect(validateBrand(s.brand)).toBeNull();
    expect(validateCompany(s.company)).toBeNull();
    expect(validateTargeting(s.targeting)).toBeNull();
    expect(validateScoring(s.scoring)).toBeNull();
  });

  it("M32-C4: the sender needs a valid email and a postal address", () => {
    expect(validateCompany({ ...s.company, sender: { ...s.company.sender, email: "nope" } })).toMatch(/email/);
    expect(validateCompany({ ...s.company, sender: { ...s.company.sender, postal_address: " " } })).toMatch(/postal/);
    // The profile step alone ignores the sender (it has its own wizard step).
    expect(validateCompanyProfile({ ...s.company, sender: { name: "", email: "", postal_address: "" } })).toBeNull();
  });

  it("M32-C4: the country is a two-letter code", () => {
    expect(validateCompanyProfile({ ...s.company, region: "Canada" })).toMatch(/two-letter/);
  });

  it("M32-C4: targeting needs a job title, a place and a fallback that exists", () => {
    expect(validateTargeting({ ...s.targeting, job_titles: [] })).toMatch(/job title/);
    expect(validateTargeting({ ...s.targeting, regions: [] })).toMatch(/place/);
    expect(validateTargeting({ ...s.targeting, fallback_category: "GONE" })).toMatch(/fallback/);
  });

  it("M32-C4: scoring weights must be above zero", () => {
    const pack = s.scoring.packs[0];
    const bad = { ...pack, dimensions: pack.dimensions.map((d, i) => (i === 0 ? { ...d, weight: 0 } : d)) };
    expect(validateScoring({ ...s.scoring, packs: [bad] })).toMatch(/weight/);
  });

  it("M32-C4: new keys follow the config formats and never collide", () => {
    expect(categoryKey("Inventory planning", [])).toBe("INVENTORY_PLANNING");
    expect(categoryKey("Inventory planning", ["INVENTORY_PLANNING"])).toBe("INVENTORY_PLANNING_2");
    expect(categoryKey("3PL ops", [])).toBe("C_3PL_OPS");
    expect(dimensionKey("Budget signals", ["budget_signals"])).toBe("budget_signals_2");
    expect(dimensionKey("Budget signals", [])).toMatch(/^[a-z][a-z0-9_]*$/);
  });

  it("M32-C4: weight shares add up to about 100 and never divide by zero", () => {
    expect(weightShares([1, 1, 2])).toEqual([25, 25, 50]);
    expect(weightShares([0, 0])).toEqual([0, 0]);
  });
});
