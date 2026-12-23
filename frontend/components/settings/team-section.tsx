"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Link2, LogOut, Trash2, Users } from "lucide-react";
import { inviteLink } from "@/lib/invite";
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
        Everyone here can sign in and use every page. People join with your invite link, or you add them here.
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

      {isOwner && <InvitePanel />}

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


const INVITE_KEY = ["account", "invite"] as const;

/** The owner's invite link (M37): anyone with it can create their own account until it expires. */
function InvitePanel() {
  const qc = useQueryClient();
  const { data: invite } = useQuery({ queryKey: INVITE_KEY, queryFn: account.invite });
  const [copied, setCopied] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: INVITE_KEY });
  const create = useMutation({ mutationFn: account.newInvite, onSuccess: refresh });
  const revoke = useMutation({ mutationFn: account.revokeInvite, onSuccess: refresh });
  const link = invite ? inviteLink(window.location.origin, invite.token) : "";

  return (
    <div className="space-y-3 border-t border-apple-divider/60 pt-4" data-testid="invite-panel">
      <div className="flex items-center gap-2">
        <Link2 className="h-4 w-4 text-apple-subtext" />
        <p className="text-sm font-medium text-apple-ink">Invite link</p>
      </div>
      <p className="text-xs text-apple-subtext">
        Anyone with this link can create their own account and use every page, until it expires or you make a new one.
      </p>
      {invite ? (
        <>
          <div className="flex gap-2">
            <input readOnly value={link} className="w-full rounded-apple-input border border-apple-divider bg-apple-bg px-3 py-2 text-xs text-apple-ink" data-testid="invite-link" />
            <button
              type="button"
              onClick={async () => {
                await navigator.clipboard?.writeText(link).catch(() => undefined);
                setCopied(true);
                setTimeout(() => setCopied(false), 2000);
              }}
              className="inline-flex shrink-0 items-center gap-1 rounded-apple-input border border-apple-divider bg-white px-3 text-sm text-apple-ink hover:bg-apple-bg"
              data-testid="invite-copy"
            >
              <Copy className="h-4 w-4" /> {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <p className="text-[11px] text-apple-subtext">Expires {formatDate(invite.expiresAt)}.</p>
          <div className="flex gap-4 text-sm">
            <button type="button" onClick={() => create.mutate()} className="text-apple-blue" data-testid="invite-new">
              Make a new link
            </button>
            <button type="button" onClick={() => revoke.mutate()} className="text-apple-red" data-testid="invite-revoke">
              Turn off
            </button>
          </div>
        </>
      ) : (
        <button
          type="button"
          onClick={() => create.mutate()}
          disabled={create.isPending}
          className="rounded-apple-pill border border-apple-divider bg-white px-4 py-2 text-sm font-medium text-apple-ink hover:bg-apple-bg disabled:opacity-50"
          data-testid="invite-create"
        >
          Create an invite link
        </button>
      )}
    </div>
  );
}
