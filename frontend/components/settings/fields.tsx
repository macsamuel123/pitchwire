"use client";

import { useState } from "react";
import { Plus, X } from "lucide-react";
import { cn } from "@/lib/utils";

export const inputClass =
  "w-full px-3 py-2 rounded-apple-input bg-apple-bg border border-apple-divider text-sm text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue transition-apple";

export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs font-medium text-apple-ink">{label}</span>
      {children}
      {hint && <span className="block text-[11px] text-apple-subtext">{hint}</span>}
    </label>
  );
}

export function TextField({ label, hint, value, onChange, placeholder, type = "text", testId }: {
  label: string; hint?: string; value: string; onChange: (v: string) => void;
  placeholder?: string; type?: string; testId?: string;
}) {
  return (
    <Field label={label} hint={hint}>
      <input
        type={type}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className={inputClass}
        data-testid={testId}
      />
    </Field>
  );
}

export function TextArea({ label, hint, value, onChange, placeholder, rows = 3, testId }: {
  label: string; hint?: string; value: string; onChange: (v: string) => void;
  placeholder?: string; rows?: number; testId?: string;
}) {
  return (
    <Field label={label} hint={hint}>
      <textarea
        value={value}
        rows={rows}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className={cn(inputClass, "resize-y")}
        data-testid={testId}
      />
    </Field>
  );
}

/** A list of short strings edited as removable chips plus an add box (Enter adds). Duplicates are ignored. */
export function ListEditor({ label, hint, values, onChange, placeholder, testId }: {
  label: string; hint?: string; values: string[]; onChange: (v: string[]) => void;
  placeholder?: string; testId?: string;
}) {
  const [draft, setDraft] = useState("");
  function add() {
    const value = draft.trim();
    if (!value) return;
    if (!values.some((v) => v.toLowerCase() === value.toLowerCase())) onChange([...values, value]);
    setDraft("");
  }
  return (
    <div className="space-y-1.5" data-testid={testId}>
      <span className="text-xs font-medium text-apple-ink">{label}</span>
      <div className="flex flex-wrap gap-1.5">
        {values.map((value, i) => (
          <span
            key={value}
            data-testid="list-chip"
            className="inline-flex items-center gap-1 rounded-full bg-apple-bg border border-apple-divider px-2.5 py-1 text-xs text-apple-ink"
          >
            {value}
            <button
              type="button"
              aria-label={`Remove ${value}`}
              onClick={() => onChange(values.filter((_, j) => j !== i))}
              className="text-apple-subtext hover:text-apple-red"
            >
              <X className="h-3 w-3" />
            </button>
          </span>
        ))}
        {values.length === 0 && <span className="text-xs text-apple-subtext">None yet.</span>}
      </div>
      <div className="flex gap-2">
        <input
          value={draft}
          placeholder={placeholder ?? "Add and press Enter"}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
          className={inputClass}
          aria-label={`Add to ${label}`}
        />
        <button
          type="button"
          onClick={add}
          aria-label={`Add ${label}`}
          className="flex items-center justify-center rounded-apple-input border border-apple-divider bg-white px-3 text-apple-ink hover:bg-apple-bg"
        >
          <Plus className="h-4 w-4" />
        </button>
      </div>
      {hint && <span className="block text-[11px] text-apple-subtext">{hint}</span>}
    </div>
  );
}

/** Save and Discard for a form section; shown only when something changed. */
export function SaveBar({ dirty, saving, saved, error, onSave, onDiscard }: {
  dirty: boolean; saving: boolean; saved: boolean; error?: string | null;
  onSave: () => void; onDiscard: () => void;
}) {
  return (
    <div className="flex items-center justify-end gap-3 pt-2" data-testid="save-bar">
      {error && <span className="mr-auto text-xs text-apple-red">{error}</span>}
      {saved && !dirty && <span className="text-xs text-apple-green" data-testid="saved">Saved</span>}
      {dirty && (
        <>
          <button type="button" onClick={onDiscard} className="text-sm text-apple-subtext hover:text-apple-ink">
            Discard
          </button>
          <button
            type="button"
            onClick={onSave}
            disabled={saving}
            data-testid="save"
            className="rounded-apple-pill bg-apple-blue px-5 py-2 text-sm font-medium text-white shadow-apple-button hover:bg-apple-blue-hover disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save changes"}
          </button>
        </>
      )}
    </div>
  );
}
