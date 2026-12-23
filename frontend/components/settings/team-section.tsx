"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LogOut, Trash2, Users } from "lucide-react";
import { account } from "@/lib/account";
import { authClient } from "@/lib/auth/client";
import { formatDate } from "@/lib/utils";
import { SettingsSection } from "./sections";
import { TextField } from "./fields";

const TEAM_KEY = ["account", "team"] as const;
const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

/** Who can sign in (M35). The owner adds teammates with a starting password and removes them. */
export function TeamSection() {
  const qc = useQueryClient();
  const { data, isError } = useQuery({ queryKey: TEAM_KEY, queryFn: account.team });
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const isOwner = data ? data.members.find((m) => m.id === data.me)?.isOwner === true : false;

  const add = useMutation({
    mutationFn: account.add,
    onSuccess: () => {
      setForm({ name: "", email: "", password: "" });
      setError(null);
      qc.invalidateQueries({ queryKey: TEAM_KEY });
    },
    onError: (e: Error) => setError(e.message),
  });
  const remove = useMutation({
    mutationFn: account.remove,
    onSuccess: () => qc.invalidateQueries({ queryKey: TEAM_KEY }),
    onError: (e: Error) => setError(e.message),
  });

  return (
    <SettingsSection icon={Users} title="Team" color="text-apple-blue">
      <p className="text-xs text-apple-subtext -mt-1">
        Everyone here can sign in and use every page. Sign-up is closed, so only the owner can add people.
      </p>
      {isError && <p className="text-sm text-apple-red">Couldn&apos;t load the team.</p>}
      <div className="divide-y divide-apple-divider/50">
        {data?.members.map((m) => (
          <div key={m.id} className="flex items-center gap-3 py-2.5" data-testid="team-member">
            <div className="min-w-0 flex-1">
              <p className="text-sm text-apple-ink truncate">
                {m.name} {m.id === data.me && <span className="text-apple-subtext">(you)</span>}
              </p>
              <p className="text-xs text-apple-subtext truncate">{m.email} · since {formatDate(m.createdAt)}</p>
            </div>
            {m.isOwner ? (
              <span className="rounded-full bg-apple-blue/10 px-2 py-0.5 text-[11px] font-medium text-apple-blue">Owner</span>
            ) : (
              isOwner && (
                <button
                  type="button"
                  aria-label={`Remove ${m.name}`}
                  onClick={() => remove.mutate(m.id)}
                  className="p-1 text-apple-subtext hover:text-apple-red"
                  data-testid="team-remove"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              )
            )}
          </div>
        ))}
      </div>

      {isOwner && (
        <form
          className="space-y-3 border-t border-apple-divider/60 pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            add.mutate(form);
          }}
        >
          <p className="text-sm font-medium text-apple-ink">Add a teammate</p>
          <div className="grid gap-3 md:grid-cols-3">
            <TextField label="Name" value={form.name} onChange={(name) => setForm({ ...form, name })} testId="team-name" />
            <TextField label="Email" type="email" value={form.email} onChange={(email) => setForm({ ...form, email })} testId="team-email" />
            <TextField
              label="Starting password"
              type="password"
              hint="At least 10 characters. Pass it on yourself."
              value={form.password}
              onChange={(password) => setForm({ ...form, password })}
              testId="team-password"
            />
          </div>
          {error && <p className="text-sm text-apple-red" data-testid="team-error">{error}</p>}
          <button
            type="submit"
            disabled={add.isPending}
            data-testid="team-add"
            className="rounded-apple-pill bg-apple-blue px-5 py-2 text-sm font-medium text-white shadow-apple-button hover:bg-apple-blue-hover disabled:opacity-50"
          >
            Add teammate
          </button>
        </form>
      )}

      {!USE_MOCKS && (
        <button
          type="button"
          onClick={async () => {
            await authClient.signOut();
            window.location.assign("/login");
          }}
          className="inline-flex items-center gap-1.5 text-sm text-apple-subtext hover:text-apple-ink"
          data-testid="team-sign-out"
        >
          <LogOut className="h-4 w-4" /> Sign out
        </button>
      )}
    </SettingsSection>
  );
}
