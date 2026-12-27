"use client";

/**
 * Settings → Connections (M38): the API keys and the mailbox this workspace uses. Values are
 * write-only: the server says whether each field is set (and the last four characters of a
 * secret), never the value itself.
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ChevronDown, CircleDashed, Server } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import type { Connection, ConnectionTest } from "@/lib/types";
import { cn } from "@/lib/utils";
import { inputClass } from "./fields";

const GROUPS: { key: string; title: string; blurb: string }[] = [
  { key: "ai", title: "AI", blurb: "Drafting, scoring and research. Claude is required to draft anything." },
  { key: "mailbox", title: "Mailbox", blurb: "Your emails go out from your own address, and replies are read from the same inbox." },
  { key: "leads", title: "Lead sources", blurb: "Job boards searched for buying signals. Add at least one, or import leads by CSV." },
  { key: "contacts", title: "Contacts", blurb: "Finding and verifying the right person's email." },
  { key: "content", title: "Content", blurb: "Publishing posts, social posting and narration." },
  { key: "observability", title: "Tracing", blurb: "Optional: see every AI call in Langfuse." },
];

export function useConnections() {
  return useQuery({ queryKey: queryKeys.connections, queryFn: api.connections.list });
}

function StatusBadge({ connection }: { connection: Connection }) {
  const fromServer = connection.configured && connection.fields.every((f) => f.source !== "saved");
  if (connection.configured) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-apple-green/10 px-2 py-0.5 text-[11px] font-medium text-apple-green" data-testid="connection-status">
        {fromServer ? <Server className="h-3 w-3" /> : <CheckCircle2 className="h-3 w-3" />}
        {fromServer ? "Set on the server" : "Connected"}
      </span>
    );
  }
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium",
        connection.required ? "bg-apple-orange/10 text-apple-orange" : "bg-apple-bg text-apple-subtext",
      )}
      data-testid="connection-status"
    >
      <CircleDashed className="h-3 w-3" />
      {connection.required ? "Needed" : "Not set"}
    </span>
  );
}

/** One connection: its fields, Save, Test and Remove. `open` starts it expanded (wizard). */
export function ConnectionCard({ connection, open = false }: { connection: Connection; open?: boolean }) {
  const qc = useQueryClient();
  const [expanded, setExpanded] = useState(open);
  const [values, setValues] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ConnectionTest | null>(null);
  const hasSaved = connection.fields.some((f) => f.source === "saved");
  const dirty = Object.values(values).some((v) => v.trim() !== "");

  // Only fields the user typed in are sent; blank ones stay as they are.
  const changed = () => Object.fromEntries(Object.entries(values).filter(([, v]) => v.trim() !== ""));
  const save = useMutation({
    mutationFn: () => api.connections.save(connection.key, changed()),
    onSuccess: (next) => {
      qc.setQueryData(queryKeys.connections, next);
      qc.invalidateQueries({ queryKey: queryKeys.config });
      qc.invalidateQueries({ queryKey: queryKeys.overview });
      setValues({});
      setError(null);
      setResult({ ok: true, message: "Saved." });
    },
    onError: (e: Error) => setError(e.message.replace(/^\d+: /, "").replace(/^\{"detail":"(.*)"\}$/, "$1")),
  });
  const remove = useMutation({
    mutationFn: () => api.connections.remove(connection.key),
    onSuccess: (next) => {
      qc.setQueryData(queryKeys.connections, next);
      setResult(null);
    },
  });
  const test = useMutation({
    // Test checks what's saved on the server, so a key typed but not saved is saved first;
    // otherwise Test would check the old key and blame the new one (M57).
    mutationFn: async () => {
      if (dirty) {
        const next = await api.connections.save(connection.key, changed());
        qc.setQueryData(queryKeys.connections, next);
        qc.invalidateQueries({ queryKey: queryKeys.overview });
        setValues({});
        setError(null);
      }
      return api.connections.test(connection.key);
    },
    onSuccess: setResult,
    onError: (e: Error) => setResult({ ok: false, message: e.message.replace(/^\d+: /, "").replace(/^\{"detail":"(.*)"\}$/, "$1") }),
  });

  return (
    <div className="apple-card-flat" data-testid={`connection-${connection.key}`}>
      <button
        type="button"
        onClick={() => setExpanded((x) => !x)}
        className="flex w-full items-center gap-3 px-4 py-3 text-left"
        aria-expanded={expanded}
      >
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-apple-ink">{connection.label}</p>
          <p className="text-xs text-apple-subtext">{connection.purpose}</p>
        </div>
        <StatusBadge connection={connection} />
        <ChevronDown className={cn("h-4 w-4 shrink-0 text-apple-subtext transition-transform", expanded && "rotate-180")} />
      </button>

      {expanded && (
        <form
          className="space-y-3 border-t border-apple-divider/60 px-4 py-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (dirty) save.mutate();
          }}
        >
          <div className="grid gap-3 md:grid-cols-2">
            {connection.fields.map((f) => (
              <label key={f.name} className="block space-y-1">
                <span className="text-xs font-medium text-apple-ink">
                  {f.label}
                  {f.optional && <span className="font-normal text-apple-subtext"> (optional)</span>}
                </span>
                <input
                  type={f.secret ? "password" : "text"}
                  inputMode={f.kind === "port" ? "numeric" : undefined}
                  autoComplete="off"
                  value={values[f.name] ?? ""}
                  placeholder={
                    f.source === "saved"
                      ? `${f.preview} (saved)`
                      : f.source === "server"
                        ? `${f.preview} (set on the server)`
                        : f.kind === "port"
                          ? f.name.startsWith("IMAP") ? "993" : "465"
                          : ""
                  }
                  onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
                  className={inputClass}
                  data-testid={`field-${f.name}`}
                />
              </label>
            ))}
          </div>
          {connection.key === "mailbox" && (
            <p className="text-[11px] text-apple-subtext">
              Use your provider&apos;s SSL settings (SMTP port 465, IMAP port 993) and an app password if your account
              has two-step sign-in. Test signs in and out; it sends nothing.
            </p>
          )}
          {error && <p className="text-sm text-apple-red" data-testid="connection-error">{error}</p>}
          {result && (
            <p className={cn("text-sm", result.ok ? "text-apple-green" : "text-apple-red")} data-testid="connection-result">
              {result.message}
            </p>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="submit"
              disabled={!dirty || save.isPending}
              data-testid="connection-save"
              className="rounded-apple-pill bg-apple-blue px-5 py-2 text-sm font-medium text-white shadow-apple-button hover:bg-apple-blue-hover disabled:opacity-40"
            >
              {save.isPending ? "Saving…" : "Save"}
            </button>
            {connection.testable && (
              <button
                type="button"
                onClick={() => test.mutate()}
                disabled={test.isPending || (!connection.configured && !dirty)}
                data-testid="connection-test"
                className="rounded-apple-pill border border-apple-divider bg-white px-4 py-2 text-sm text-apple-ink hover:bg-apple-bg disabled:opacity-40"
              >
                {test.isPending ? "Testing…" : dirty ? "Save and test" : "Test"}
              </button>
            )}
            {hasSaved && (
              <button
                type="button"
                onClick={() => remove.mutate()}
                className="ml-auto text-sm text-apple-subtext hover:text-apple-red"
                data-testid="connection-remove"
              >
                Remove saved
              </button>
            )}
          </div>
        </form>
      )}
    </div>
  );
}

export function ConnectionsSection() {
  const { data, isError } = useConnections();
  if (isError) return <p className="text-sm text-apple-red">Couldn&apos;t load connections. Is the backend running?</p>;
  if (!data) return null;
  return (
    <div className="space-y-8" data-testid="connections">
      <p className="text-xs text-apple-subtext">
        Keys and passwords are stored encrypted and never shown again after saving. A value saved here replaces the
        same setting on the server.
      </p>
      {GROUPS.map((group) => {
        const items = data.filter((c) => c.group === group.key);
        if (items.length === 0) return null;
        return (
          <section key={group.key} className="space-y-3">
            <div>
              <h3 className="text-sm font-semibold text-apple-ink">{group.title}</h3>
              <p className="text-xs text-apple-subtext">{group.blurb}</p>
            </div>
            {items.map((c) => (
              <ConnectionCard key={c.key} connection={c} />
            ))}
          </section>
        );
      })}
    </div>
  );
}
