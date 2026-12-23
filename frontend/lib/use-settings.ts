"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import { queryKeys } from "./query-keys";
import type { EditableSettings, SettingsSectionKey, WorkspaceSettings } from "./types";

export function useSettings() {
  return useQuery({ queryKey: queryKeys.settings, queryFn: api.settings.get });
}

/**
 * A local draft of one settings section: edit freely, then save or discard.
 * `validate` runs before saving; its message is shown instead of calling the API.
 */
export function useSectionDraft<K extends SettingsSectionKey>(
  section: K,
  validate: (value: EditableSettings[K]) => string | null,
) {
  const qc = useQueryClient();
  const { data } = useSettings();
  const saved = data?.[section];
  const [draft, setDraft] = useState<EditableSettings[K] | undefined>(saved);
  const [error, setError] = useState<string | null>(null);
  const [justSaved, setJustSaved] = useState(false);

  useEffect(() => {
    if (saved && draft === undefined) setDraft(saved);
  }, [saved, draft]);

  const mutation = useMutation({
    mutationFn: (value: EditableSettings[K]) => api.settings.update(section, value),
    onSuccess: (next: WorkspaceSettings) => {
      qc.setQueryData(queryKeys.settings, next);
      qc.invalidateQueries({ queryKey: queryKeys.config });
      setDraft(next[section]);
      setJustSaved(true);
      setTimeout(() => setJustSaved(false), 2500);
    },
    onError: (e: Error) => setError(e.message),
  });

  const dirty = draft !== undefined && saved !== undefined && JSON.stringify(draft) !== JSON.stringify(saved);

  return {
    draft,
    setDraft: (value: EditableSettings[K]) => {
      setError(null);
      setDraft(value);
    },
    dirty,
    saving: mutation.isPending,
    saved: justSaved,
    error,
    save: () => {
      if (!draft) return;
      const problem = validate(draft);
      if (problem) return setError(problem);
      mutation.mutate(draft);
    },
    discard: () => {
      setError(null);
      setDraft(saved);
    },
  };
}
