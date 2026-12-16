"use client";

import { useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { FileUp, X } from "lucide-react";
import { Modal } from "@/components/ui/modal";
import { api } from "@/lib/api";
import type { ImportResult } from "@/lib/types";

const COLUMNS = "company_name, company_domain, contact_name, contact_email, contact_title, country, notes";

/** Upload a CSV of companies; shows what was created, skipped and rejected (M20-C5). */
export function ImportLeadsModal({
  open,
  onClose,
  onImported,
}: {
  open: boolean;
  onClose: () => void;
  onImported: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);

  const importMutation = useMutation({
    mutationFn: (f: File) => api.leads.importCsv(f),
    onSuccess: (res) => {
      setResult(res);
      onImported();
    },
  });

  const close = () => {
    setFile(null);
    setResult(null);
    importMutation.reset();
    onClose();
  };

  return (
    <Modal open={open} onClose={close} label="Import leads" maxWidth="max-w-md">
      <div className="apple-card shadow-2xl flex flex-col" style={{ maxHeight: "calc(100dvh - 2rem)", overflow: "hidden" }}>
        <div className="flex items-center justify-between px-6 pt-6 pb-4 flex-shrink-0">
          <div className="flex items-center gap-2">
            <FileUp className="h-4 w-4 text-apple-blue" />
            <h3 className="text-base font-semibold text-apple-ink">Import Leads</h3>
          </div>
          <button onClick={close} aria-label="Close" className="text-apple-subtext hover:text-apple-ink transition-apple">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 pb-2 space-y-4">
          {!result ? (
            <>
              <p className="text-sm text-apple-subtext">
                Upload a CSV with a header row, at most 500 rows. <span className="text-apple-ink font-medium">company_name</span>{" "}
                and <span className="text-apple-ink font-medium">company_domain</span> are required.
              </p>
              <p className="text-[11px] text-apple-subtext bg-apple-bg rounded-xl border border-apple-divider/60 p-3 font-mono break-words">
                {COLUMNS}
              </p>
              <input
                ref={input}
                type="file"
                accept=".csv,text/csv"
                data-testid="import-file"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              <button
                onClick={() => input.current?.click()}
                className="w-full border border-dashed border-apple-divider rounded-xl py-6 text-sm text-apple-subtext hover:bg-apple-bg transition-colors min-h-[44px]"
              >
                {file ? file.name : "Choose a CSV file"}
              </button>
              {importMutation.isError && (
                <p className="text-xs text-apple-red">{(importMutation.error as Error).message}</p>
              )}
            </>
          ) : (
            <div data-testid="import-result" className="space-y-3">
              <div className="grid grid-cols-3 gap-2 text-center">
                <Count label="Created" value={result.created} className="text-apple-green" testId="import-created" />
                <Count label="Duplicates" value={result.skipped_duplicates} className="text-apple-subtext" testId="import-skipped" />
                <Count label="Rejected" value={result.rejected.length} className="text-apple-red" testId="import-rejected" />
              </div>
              {result.created > 0 && (
                <p className="text-xs text-apple-subtext">
                  New leads are being scored and drafted in the background. Nothing is sent until you approve it.
                </p>
              )}
              {result.rejected.length > 0 && (
                <ul className="space-y-1 text-xs" data-testid="import-rejections">
                  {result.rejected.map((r) => (
                    <li key={r.row} className="flex gap-2">
                      <span className="text-apple-subtext shrink-0">Row {r.row}</span>
                      <span className="text-apple-ink">{r.reason}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        <div className="flex gap-2 px-6 py-4 flex-shrink-0">
          {!result ? (
            <>
              <button
                onClick={close}
                className="flex-1 px-4 py-2 min-h-[44px] sm:min-h-0 border border-apple-divider bg-white text-sm font-medium text-apple-ink rounded-apple-input"
              >
                Cancel
              </button>
              <button
                onClick={() => file && importMutation.mutate(file)}
                disabled={!file || importMutation.isPending}
                className="flex-1 px-4 py-2 min-h-[44px] sm:min-h-0 bg-apple-blue text-white text-sm font-medium rounded-apple-input shadow-apple-button disabled:opacity-50"
              >
                {importMutation.isPending ? "Importing…" : "Import"}
              </button>
            </>
          ) : (
            <button
              onClick={close}
              className="flex-1 px-4 py-2 min-h-[44px] sm:min-h-0 bg-apple-blue text-white text-sm font-medium rounded-apple-input shadow-apple-button"
            >
              Done
            </button>
          )}
        </div>
      </div>
    </Modal>
  );
}

function Count({ label, value, className, testId }: { label: string; value: number; className: string; testId: string }) {
  return (
    <div className="rounded-xl bg-apple-bg border border-apple-divider/60 py-3">
      <p className={`text-xl font-semibold ${className}`} data-testid={testId}>{value}</p>
      <p className="text-[11px] text-apple-subtext">{label}</p>
    </div>
  );
}
