/**
 * Client-side checks for the settings forms (M32). They catch the obvious gaps before saving;
 * the backend validates again with the config schema (M33), which stays the source of truth.
 */
import type { BrandSettings, CompanySettings, ScoringSettings, TargetingSettings } from "./types";

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const COUNTRY = /^[A-Z]{2}$/;

export function validateBrand(brand: BrandSettings): string | null {
  if (!brand.app_name.trim()) return "Give the app a name.";
  if (brand.app_name.length > 40) return "Keep the app name under 40 characters.";
  return null;
}

/** The profile fields only; the sender is checked separately (its own wizard step). */
export function validateCompanyProfile(company: CompanySettings): string | null {
  if (!company.name.trim()) return "Add your company name.";
  if (!COUNTRY.test(company.region)) return "Country is a two-letter code, like CA or US.";
  if (company.website && !/^https?:\/\/\S+$/.test(company.website)) return "Website starts with https://";
  return null;
}

export function validateCompany(company: CompanySettings): string | null {
  return validateCompanyProfile(company) ?? validateSender(company);
}

export function validateSender(company: CompanySettings): string | null {
  if (!company.sender.name.trim()) return "Add the sender's name.";
  if (!EMAIL.test(company.sender.email)) return "Add a valid sender email.";
  if (!company.sender.postal_address.trim()) return "Anti-spam laws need a postal address in every email.";
  return null;
}

export function validateTargeting(targeting: TargetingSettings): string | null {
  if (targeting.categories.length === 0) return "Add at least one signal category.";
  if (!targeting.categories.some((c) => c.key === targeting.fallback_category))
    return "Pick a fallback category from the list.";
  if (targeting.categories.some((c) => !c.label.trim())) return "Every category needs a name.";
  if (targeting.job_titles.length === 0) return "Add at least one job title to search for.";
  if (targeting.regions.length === 0) return "Add at least one place to search.";
  if (targeting.regions.some((r) => !COUNTRY.test(r.country) || !r.location.trim()))
    return "Each search place needs a country code and a location.";
  return null;
}

export function validateScoring(scoring: ScoringSettings): string | null {
  const pack = scoring.packs.find((p) => p.id === scoring.active_pack);
  if (!pack) return "Pick a scoring pack.";
  if (pack.dimensions.length === 0) return "Add at least one scoring dimension.";
  if (pack.dimensions.some((d) => !d.label.trim() || !d.rubric.trim()))
    return "Every dimension needs a name and a rubric.";
  if (pack.dimensions.some((d) => !(d.weight > 0))) return "Every weight must be above zero.";
  if (pack.tiers.length === 0) return "Add at least one tier.";
  return null;
}

/** UPPER_SNAKE key for a new signal category, unique among the existing keys. */
export function categoryKey(label: string, existing: string[]): string {
  const base =
    label
      .normalize("NFKD")
      .replace(/[^A-Za-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .toUpperCase() || "CATEGORY";
  const start = /^[A-Z]/.test(base) ? base : `C_${base}`;
  let key = start;
  for (let n = 2; existing.includes(key); n++) key = `${start}_${n}`;
  return key;
}

/** lower_snake key for a new scoring dimension, unique among the existing keys. */
export function dimensionKey(label: string, existing: string[]): string {
  return categoryKey(label, existing.map((k) => k.toUpperCase())).toLowerCase();
}

/** Each dimension's share of the total weight, as whole percentages. */
export function weightShares(weights: number[]): number[] {
  const total = weights.reduce((sum, w) => sum + (w > 0 ? w : 0), 0);
  return weights.map((w) => (total > 0 && w > 0 ? Math.round((w / total) * 100) : 0));
}
