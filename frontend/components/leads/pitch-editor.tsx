"use client";

import { useState, useEffect } from "react";
import { RotateCcw, Sparkles } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";

interface PitchEditorProps {
  leadId: number;
  initialText: string | null;
  onTextChange: (text: string) => void;
}

const MAX_CHARS = 10000;

export function PitchEditor({ leadId, initialText, onTextChange }: PitchEditorProps) {
  const [text, setText] = useState(initialText ?? "");
  const [isDirty, setIsDirty] = useState(false);

  // Seed parent state on mount so it always reflects what's in the editor
  useEffect(() => {
    onTextChange(initialText ?? "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const generateMutation = useMutation({
    mutationKey: ["activity", "Drafting pitch"], mutationFn: () => api.pitch.generate(leadId),
    onSuccess: (res) => {
      setText(res.draft_pitch_text);
      onTextChange(res.draft_pitch_text);
      setIsDirty(false);
    },
  });

  const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setText(e.target.value);
    setIsDirty(true);
    onTextChange(e.target.value);
  };

  const handleReset = () => {
    setText(initialText ?? "");
    setIsDirty(false);
    onTextChange(initialText ?? "");
  };

  const remaining = MAX_CHARS - text.length;

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <label className="text-xs font-semibold text-apple-ink uppercase tracking-wider">
          Drafted Pitch
        </label>
        <div className="flex items-center gap-2">
          {isDirty && (
            <button
              onClick={handleReset}
              className="flex items-center gap-1 text-xs text-apple-subtext hover:text-apple-ink transition-apple"
            >
              <RotateCcw className="h-3 w-3" /> Reset
            </button>
          )}
          <button
            onClick={() => generateMutation.mutate()}
            disabled={generateMutation.isPending}
            className="flex items-center gap-1 text-xs text-apple-blue hover:text-blue-700 transition-apple disabled:opacity-50"
          >
            <Sparkles className="h-3 w-3" />
            {generateMutation.isPending ? "Generating..." : text ? "Regenerate" : "Generate Pitch"}
          </button>
        </div>
      </div>

      <div className="relative">
        <textarea
          value={text}
          onChange={handleChange}
          rows={18}
          maxLength={MAX_CHARS}
          placeholder="Click 'Generate Pitch' to create a personalised cold email."
          className={cn(
            "w-full rounded-apple-input bg-apple-bg border border-apple-divider px-4 py-3",
            "text-sm text-apple-ink leading-relaxed resize-none",
            "placeholder:text-apple-subtext/50",
            "focus:outline-none focus:ring-2 focus:ring-apple-blue focus:border-transparent",
            "transition-all duration-150 ease-apple"
          )}
        />
        <div className="absolute bottom-3 right-3">
          <span className={cn(
            "text-[10px] tabular-nums",
            remaining < 50 ? "text-apple-red" : "text-apple-subtext/50"
          )}>
            {remaining}
          </span>
        </div>
      </div>

      {generateMutation.isError && (
        <p className="text-xs text-red-500">Failed to generate pitch. Check Anthropic API key.</p>
      )}
    </div>
  );
}
