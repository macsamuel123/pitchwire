"use client";

/**
 * Controlled forms for each settings section (M32). Settings tabs and the setup wizard both
 * render these, so a field looks and behaves the same in both places.
 */
import { Plus, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import type {
  BrandSettings,
  CompanySettings,
  ComplianceView,
  ScoringSettings,
  TargetingSettings,
} from "@/lib/types";
import { SIGNAL_COLORS, accentHex } from "@/lib/signal-colors";
import { BrandMark as UiBrandMark } from "@/components/ui/brand-mark";
import { categoryKey, dimensionKey, weightShares } from "@/lib/settings-validation";
import { cn } from "@/lib/utils";
import { Field, ListEditor, TextArea, TextField, inputClass } from "./fields";

const MAX_LOGO_BYTES = 1_000_000;

export function BrandMark({ brand, size = "md" }: { brand: BrandSettings; size?: "md" | "lg" }) {
  return <UiBrandMark appName={brand.app_name} logoUrl={brand.logo_url} accent={brand.accent} size={size} />;
}

export function BrandForm({ value, onChange, companyName }: {
  value: BrandSettings; onChange: (v: BrandSettings) => void; companyName: string;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [logoError, setLogoError] = useState<string | null>(null);

  function pickLogo(file: File | undefined) {
    if (!file) return;
    if (!file.type.startsWith("image/")) return setLogoError("Pick an image file (PNG, SVG or JPG).");
    if (file.size > MAX_LOGO_BYTES) return setLogoError("Keep the logo under 1 MB.");
    setLogoError(null);
    const reader = new FileReader();
    reader.onload = () => onChange({ ...value, logo_url: String(reader.result) });
    reader.readAsDataURL(file);
  }

  return (
    <div className="grid gap-6 md:grid-cols-[1fr_16rem]">
      <div className="space-y-4">
        <TextField
          label="App name"
          hint="Shown in the sidebar, the browser tab and pitch decks. Use your own product name."
          value={value.app_name}
          onChange={(app_name) => onChange({ ...value, app_name })}
          placeholder="Acme Growth"
          testId="brand-app-name"
        />
        <Field label="Logo" hint="PNG, SVG or JPG under 1 MB. Without one, the first letter of the app name is used.">
          <div className="flex items-center gap-3">
            <BrandMark brand={value} size="lg" />
            <button
              type="button"
              onClick={() => fileRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-apple-input border border-apple-divider bg-white px-3 py-2 text-sm text-apple-ink hover:bg-apple-bg"
            >
              <Upload className="h-4 w-4" /> Upload
            </button>
            {value.logo_url && (
              <button type="button" onClick={() => onChange({ ...value, logo_url: "" })} className="text-sm text-apple-subtext hover:text-apple-red">
                Remove
              </button>
            )}
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              className="hidden"
              data-testid="brand-logo-input"
              onChange={(e) => pickLogo(e.target.files?.[0])}
            />
          </div>
          {logoError && <span className="block text-[11px] text-apple-red">{logoError}</span>}
        </Field>
        <div className="space-y-1.5">
          <span className="text-xs font-medium text-apple-ink">Accent colour</span>
          <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Accent colour">
            {Object.keys(SIGNAL_COLORS).map((token) => (
              <button
                key={token}
                type="button"
                role="radio"
                aria-checked={value.accent === token}
                aria-label={token}
                onClick={() => onChange({ ...value, accent: token })}
                style={{ backgroundColor: accentHex(token) }}
                className={cn(
                  "h-8 w-8 rounded-full ring-offset-2 transition-apple",
                  value.accent === token ? "ring-2 ring-apple-ink" : "hover:scale-105",
                )}
              />
            ))}
          </div>
        </div>
      </div>

      <div className="space-y-2">
        <span className="text-xs font-medium text-apple-subtext">Preview</span>
        <div className="apple-card-flat p-4 space-y-4" data-testid="brand-preview">
          <div className="flex items-center gap-2.5">
            <BrandMark brand={value} />
            <div className="min-w-0">
              <p className="text-[13px] font-semibold text-apple-ink truncate">{value.app_name || "Your app"}</p>
              <p className="text-[10px] text-apple-subtext truncate">{companyName}</p>
            </div>
          </div>
          <div className="space-y-1">
            {["Overview", "Lead Pipeline", "Outreach"].map((item, i) => (
              <div
                key={item}
                style={i === 0 ? { backgroundColor: accentHex(value.accent) } : undefined}
                className={cn("rounded-lg px-2.5 py-1.5 text-xs", i === 0 ? "text-white" : "text-apple-subtext")}
              >
                {item}
              </div>
            ))}
          </div>
          <span className="inline-block rounded-full px-3 py-1 text-xs text-white" style={{ backgroundColor: accentHex(value.accent) }}>
            Approve
          </span>
        </div>
      </div>
    </div>
  );
}

export function CompanyForm({ value, onChange }: { value: CompanySettings; onChange: (v: CompanySettings) => void }) {
  const set = (patch: Partial<CompanySettings>) => onChange({ ...value, ...patch });
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        <TextField label="Company name" value={value.name} onChange={(name) => set({ name })} placeholder="Acme Consulting" testId="company-name-input" />
        <TextField label="Website" value={value.website} onChange={(website) => set({ website })} placeholder="https://acme.com" />
      </div>
      <TextField
        label="One-line description"
        hint="What you do and for whom. Pitches and posts use it."
        value={value.tagline}
        onChange={(tagline) => set({ tagline })}
        placeholder="Analytics for mid-size distributors"
      />
      <TextField
        label="Country (two letters)"
        hint="Where you send from, like CA or US. It decides which anti-spam rules apply to you."
        value={value.region}
        onChange={(region) => set({ region: region.toUpperCase().slice(0, 2) })}
        placeholder="CA"
        testId="company-region"
      />
      <ListEditor label="Services" hint="What you sell, added one at a time. Pitches pick the one that fits." values={value.services} onChange={(services) => set({ services })} placeholder="Add a service" />
      <TextArea label="Writing tone" hint="How your emails and posts should sound." value={value.tone} onChange={(tone) => set({ tone })} placeholder="Plain, specific, no buzzwords." />
      <TextField
        label="Call to action"
        hint="What every pitch asks for, like a 15-minute call or a free pilot."
        value={value.call_to_action}
        onChange={(call_to_action) => set({ call_to_action })}
        placeholder="Worth a 15-minute call next week?"
      />
    </div>
  );
}

export function SenderForm({ value, onChange }: { value: CompanySettings; onChange: (v: CompanySettings) => void }) {
  const set = (patch: Partial<CompanySettings["sender"]>) => onChange({ ...value, sender: { ...value.sender, ...patch } });
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        <TextField label="Sender name" value={value.sender.name} onChange={(name) => set({ name })} placeholder="Sam Lee" testId="sender-name" />
        <TextField label="Sender email" type="email" value={value.sender.email} onChange={(email) => set({ email })} placeholder="sam@acme.com" testId="sender-email" />
      </div>
      <TextArea
        label="Postal address"
        hint="Anti-spam laws (CASL, CAN-SPAM) need a real postal address in every email's footer."
        value={value.sender.postal_address}
        onChange={(postal_address) => set({ postal_address })}
        rows={2}
        testId="sender-address"
      />
      <p className="text-[11px] text-apple-subtext">
        The mailbox itself (server and password) is added under Connections, where it&apos;s stored encrypted.
      </p>
    </div>
  );
}

function ColorPicker({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) {
  return (
    <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={`${label} colour`}>
      {Object.keys(SIGNAL_COLORS).map((token) => (
        <button
          key={token}
          type="button"
          role="radio"
          aria-checked={value === token}
          aria-label={token}
          onClick={() => onChange(token)}
          className={cn("h-5 w-5 rounded-full ring-offset-1", SIGNAL_COLORS[token].bar, value === token && "ring-2 ring-apple-ink")}
        />
      ))}
    </div>
  );
}

export function TargetingForm({ value, onChange, compact = false }: {
  value: TargetingSettings; onChange: (v: TargetingSettings) => void; compact?: boolean;
}) {
  const set = (patch: Partial<TargetingSettings>) => onChange({ ...value, ...patch });
  const [newCategory, setNewCategory] = useState("");

  function addCategory() {
    const label = newCategory.trim();
    if (!label) return;
    const key = categoryKey(label, value.categories.map((c) => c.key));
    const used = new Set(value.categories.map((c) => c.color));
    const color = Object.keys(SIGNAL_COLORS).find((t) => !used.has(t)) ?? "slate";
    const categories = [...value.categories, { key, label, color, keywords: [] }];
    set({ categories, fallback_category: value.fallback_category || key });
    setNewCategory("");
  }

  function updateCategory(i: number, patch: Partial<TargetingSettings["categories"][number]>) {
    set({ categories: value.categories.map((c, j) => (j === i ? { ...c, ...patch } : c)) });
  }

  function removeCategory(i: number) {
    const categories = value.categories.filter((_, j) => j !== i);
    const fallback = categories.some((c) => c.key === value.fallback_category) ? value.fallback_category : (categories[0]?.key ?? "");
    set({ categories, fallback_category: fallback });
  }

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        <h4 className="text-sm font-semibold text-apple-ink">Who to look for</h4>
        <ListEditor label="Job titles" hint="Postings with these titles are searched on the job boards." values={value.job_titles} onChange={(job_titles) => set({ job_titles })} placeholder="Operations manager" testId="job-titles" />
        <ListEditor label="Keywords" hint="Words in a posting that show it fits." values={value.keywords} onChange={(keywords) => set({ keywords })} />
        {!compact && <ListEditor label="Technologies" values={value.technologies} onChange={(technologies) => set({ technologies })} placeholder="Add a tool and press Enter" />}
        <div className="space-y-2 rounded-apple-input border border-apple-divider bg-apple-bg/40 p-3" data-testid="relevance">
          <label className="flex items-start gap-2.5 cursor-pointer">
            <input
              type="checkbox"
              checked={value.relevance.require_title_and_keywords}
              onChange={(e) => set({ relevance: { ...value.relevance, require_title_and_keywords: e.target.checked } })}
              data-testid="require-title-and-keywords"
              className="mt-0.5 h-4 w-4 accent-apple-blue"
            />
            <span className="text-sm text-apple-ink">
              Require a keyword alongside a matching job title
              <span className="block text-xs text-apple-subtext">
                On: a matching role at an off-niche employer is dropped unless the posting also has one of your keywords. Off: a matching title is kept on its own.
              </span>
            </span>
          </label>
          <div className="flex items-center gap-2 pl-6.5">
            <label className="text-xs text-apple-subtext" htmlFor="min-matches">Keywords a posting needs</label>
            <input
              id="min-matches"
              type="number"
              min={0}
              value={value.relevance.min_description_matches}
              onChange={(e) => set({ relevance: { ...value.relevance, min_description_matches: Math.max(0, Number(e.target.value) || 0) } })}
              data-testid="min-description-matches"
              className="w-16 rounded-apple-input border border-apple-divider bg-white px-2 py-1 text-sm text-apple-ink"
            />
          </div>
        </div>
        <div className="space-y-1.5" data-testid="search-regions">
          <span className="text-xs font-medium text-apple-ink">Where to search</span>
          {value.regions.map((region, i) => (
            <div key={i} className="flex gap-2">
              <input
                aria-label="Country code"
                value={region.country}
                maxLength={2}
                onChange={(e) =>
                  set({ regions: value.regions.map((r, j) => (j === i ? { ...r, country: e.target.value.toUpperCase() } : r)) })
                }
                className={cn(inputClass, "w-16")}
              />
              <input
                aria-label="Location"
                value={region.location}
                placeholder="City, province or state"
                onChange={(e) => set({ regions: value.regions.map((r, j) => (j === i ? { ...r, location: e.target.value } : r)) })}
                className={inputClass}
              />
              <button type="button" aria-label="Remove place" onClick={() => set({ regions: value.regions.filter((_, j) => j !== i) })} className="px-2 text-apple-subtext hover:text-apple-red">
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))}
          <button type="button" onClick={() => set({ regions: [...value.regions, { country: "", location: "" }] })} className="inline-flex items-center gap-1 text-xs font-medium text-apple-blue">
            <Plus className="h-3.5 w-3.5" /> Add a place
          </button>
        </div>
      </div>

      <div className="space-y-3">
        <h4 className="text-sm font-semibold text-apple-ink">Signal categories</h4>
        <p className="text-xs text-apple-subtext -mt-1">
          Each lead is sorted into one category, which picks the pitch angle and case study. Leads that fit none go to the fallback.
        </p>
        {value.categories.map((category, i) => (
          <div key={category.key} className="apple-card-flat p-4 space-y-3" data-testid="category-card">
            <div className="flex items-center gap-2">
              <input
                aria-label="Category name"
                value={category.label}
                onChange={(e) => updateCategory(i, { label: e.target.value })}
                className={cn(inputClass, "font-medium")}
              />
              <label className="flex shrink-0 items-center gap-1 text-[11px] text-apple-subtext">
                <input
                  type="radio"
                  name="fallback"
                  checked={value.fallback_category === category.key}
                  onChange={() => set({ fallback_category: category.key })}
                />
                Fallback
              </label>
              <button type="button" aria-label={`Remove ${category.label}`} onClick={() => removeCategory(i)} className="px-1 text-apple-subtext hover:text-apple-red">
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
            <ColorPicker label={category.label} value={category.color} onChange={(color) => updateCategory(i, { color })} />
            {!compact && (
              <ListEditor label="Keywords for this category" values={category.keywords} onChange={(keywords) => updateCategory(i, { keywords })} />
            )}
          </div>
        ))}
        <div className="flex gap-2">
          <input
            value={newCategory}
            placeholder="New category, like Inventory planning"
            onChange={(e) => setNewCategory(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                addCategory();
              }
            }}
            className={inputClass}
            data-testid="new-category"
          />
          <button type="button" onClick={addCategory} className="inline-flex shrink-0 items-center gap-1 rounded-apple-input border border-apple-divider bg-white px-3 text-sm text-apple-ink hover:bg-apple-bg">
            <Plus className="h-4 w-4" /> Add
          </button>
        </div>
      </div>

      {!compact && (
        <div className="space-y-4">
          <h4 className="text-sm font-semibold text-apple-ink">Who to keep out</h4>
          <ListEditor label="Excluded companies" hint="Never pitched, for example existing clients." values={value.excluded_companies} onChange={(excluded_companies) => set({ excluded_companies })} />
          <ListEditor label="Competitors" hint="Their postings are dropped by the noise gate." values={value.competitors} onChange={(competitors) => set({ competitors })} />
          <ListEditor label="Staffing agencies" hint="Postings from these recruiters are dropped." values={value.noise_gate.staffing_agencies} onChange={(staffing_agencies) => set({ noise_gate: { ...value.noise_gate, staffing_agencies } })} testId="staffing-agencies" />
          <ListEditor label="Recruiter terms" hint="A posting whose text contains one of these is dropped as a recruiter, not a direct employer." values={value.noise_gate.recruiter_terms} onChange={(recruiter_terms) => set({ noise_gate: { ...value.noise_gate, recruiter_terms } })} testId="recruiter-terms" />
        </div>
      )}
    </div>
  );
}

export function ScoringForm({ value, onChange }: { value: ScoringSettings; onChange: (v: ScoringSettings) => void }) {
  const index = Math.max(0, value.packs.findIndex((p) => p.id === value.active_pack));
  const pack = value.packs[index];
  const [newDimension, setNewDimension] = useState("");
  if (!pack) return <p className="text-sm text-apple-subtext">No scoring pack yet.</p>;

  const setPack = (patch: Partial<typeof pack>) =>
    onChange({ ...value, packs: value.packs.map((p, j) => (j === index ? { ...p, ...patch } : p)) });
  const shares = weightShares(pack.dimensions.map((d) => d.weight));

  function addDimension() {
    const label = newDimension.trim();
    if (!label) return;
    const key = dimensionKey(label, pack.dimensions.map((d) => d.key));
    setPack({ dimensions: [...pack.dimensions, { key, label, weight: 1, rubric: `Score ${label}: ${pack.scale.min} = weak, ${pack.scale.max} = strong.` }] });
    setNewDimension("");
  }

  return (
    <div className="space-y-6">
      {value.packs.length > 1 && (
        <Field label="Active scoring pack">
          <select value={value.active_pack} onChange={(e) => onChange({ ...value, active_pack: e.target.value })} className={inputClass}>
            {value.packs.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
        </Field>
      )}
      <TextField label="Score name" hint="Shown on each lead, like 'Ops maturity'." value={pack.label} onChange={(label) => setPack({ label })} />

      <div className="space-y-3">
        <h4 className="text-sm font-semibold text-apple-ink">Dimensions</h4>
        <p className="text-xs text-apple-subtext -mt-1">
          The model scores each dimension from {pack.scale.min} to {pack.scale.max} using its rubric. Weights set how much each one counts.
        </p>
        {pack.dimensions.map((dimension, i) => (
          <div key={dimension.key} className="apple-card-flat p-4 space-y-3" data-testid="dimension-card">
            <div className="flex items-center gap-2">
              <input
                aria-label="Dimension name"
                value={dimension.label}
                onChange={(e) => setPack({ dimensions: pack.dimensions.map((d, j) => (j === i ? { ...d, label: e.target.value } : d)) })}
                className={cn(inputClass, "font-medium")}
              />
              <input
                aria-label={`Weight for ${dimension.label}`}
                type="number"
                min={0.1}
                step={0.1}
                value={dimension.weight}
                onChange={(e) =>
                  setPack({ dimensions: pack.dimensions.map((d, j) => (j === i ? { ...d, weight: Number(e.target.value) } : d)) })
                }
                className={cn(inputClass, "w-20")}
              />
              <span className="w-10 shrink-0 text-right text-xs text-apple-subtext" data-testid="weight-share">{shares[i]}%</span>
              <button
                type="button"
                aria-label={`Remove ${dimension.label}`}
                onClick={() => setPack({ dimensions: pack.dimensions.filter((_, j) => j !== i) })}
                className="px-1 text-apple-subtext hover:text-apple-red"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
            <textarea
              aria-label={`Rubric for ${dimension.label}`}
              value={dimension.rubric}
              rows={2}
              onChange={(e) => setPack({ dimensions: pack.dimensions.map((d, j) => (j === i ? { ...d, rubric: e.target.value } : d)) })}
              className={cn(inputClass, "resize-y text-xs")}
            />
          </div>
        ))}
        <div className="flex gap-2">
          <input
            value={newDimension}
            placeholder="New dimension, like Budget signals"
            onChange={(e) => setNewDimension(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                addDimension();
              }
            }}
            className={inputClass}
          />
          <button type="button" onClick={addDimension} className="inline-flex shrink-0 items-center gap-1 rounded-apple-input border border-apple-divider bg-white px-3 text-sm text-apple-ink hover:bg-apple-bg">
            <Plus className="h-4 w-4" /> Add
          </button>
        </div>
      </div>

      <div className="space-y-2">
        <h4 className="text-sm font-semibold text-apple-ink">Tiers</h4>
        <p className="text-xs text-apple-subtext -mt-1">A lead lands in the highest tier whose minimum (out of 100) it reaches.</p>
        {pack.tiers.map((tier, i) => (
          <div key={i} className="flex gap-2" data-testid="tier-row">
            <input
              aria-label="Tier minimum"
              type="number"
              min={0}
              max={100}
              value={tier.min_total}
              onChange={(e) => setPack({ tiers: pack.tiers.map((t, j) => (j === i ? { ...t, min_total: Number(e.target.value) } : t)) })}
              className={cn(inputClass, "w-20")}
            />
            <input
              aria-label="Tier name"
              value={tier.label}
              onChange={(e) => setPack({ tiers: pack.tiers.map((t, j) => (j === i ? { ...t, label: e.target.value } : t)) })}
              className={inputClass}
            />
          </div>
        ))}
      </div>
    </div>
  );
}

export function ComplianceSummary({ value }: { value: ComplianceView }) {
  return (
    <div className="space-y-4" data-testid="compliance-view">
      <p className="text-xs text-apple-subtext">
        These rules decide whether an email may be sent, checked on the server at send time. They&apos;re shown here
        but can only be changed in <code>compliance.yaml</code>, so the safety check can&apos;t be switched off by a click.
      </p>
      {value.regions.map((region) => (
        <div key={region.key} className="apple-card-flat p-4 space-y-2" data-testid="compliance-region">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-apple-ink">
              {region.key} · {region.law}
            </p>
            {region.key === value.sender_region && (
              <span className="rounded-full bg-apple-blue/10 px-2 py-0.5 text-[11px] font-medium text-apple-blue">Your region</span>
            )}
          </div>
          <ul className="space-y-1">
            {region.rules.map((rule) => (
              <li key={rule.id} className="text-xs text-apple-ink">• {rule.summary}</li>
            ))}
          </ul>
        </div>
      ))}
      <p className="text-[11px] text-apple-subtext">
        Recipients in other regions get those regions&apos; rules too, and an unknown country gets every region&apos;s rules.
      </p>
    </div>
  );
}
