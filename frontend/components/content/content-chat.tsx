"use client";

/**
 * The content assistant (M44): a chat with an agent that researches topics, drafts and rewrites
 * posts, plans the calendar and drafts social posts and scripts. It reasons step by step and
 * calls tools (ReAct); each reply shows those steps, collapsed. It only ever creates or edits
 * drafts: approving, publishing and posting stay with a person.
 */
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, FileText, MessageSquarePlus, Send, Sparkles, Trash2, Wrench } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn, formatDate } from "@/lib/utils";
import type { AgentStep, Chat, ChatMessage, ContentPost } from "@/lib/types";

const SUGGESTIONS = [
  "Draft a post on the next topic",
  "Suggest 3 new topics with sources",
  "Plan the next 4 weeks",
  "Turn the open post into a LinkedIn post",
];

const TOOL_LABELS: Record<string, string> = {
  list_posts: "Looked at the posts",
  read_post: "Read a post",
  draft_post: "Drafted a post",
  rewrite_post: "Rewrote a post",
  research_topics: "Researched topics",
  plan_calendar: "Planned the calendar",
  draft_social: "Drafted a social post",
  draft_script: "Drafted a narration script",
};

/** Bold (**text**) and line breaks; everything else is plain text, so nothing can inject markup. */
function RichText({ text }: { text: string }) {
  return (
    <>
      {text.split("\n").map((line, i) => (
        <p key={i} className={i > 0 ? "mt-2" : undefined}>
          {line.split(/(\*\*[^*]+\*\*)/g).map((part, j) =>
            part.startsWith("**") && part.endsWith("**") ? (
              <strong key={j} className="font-semibold">{part.slice(2, -2)}</strong>
            ) : (
              <span key={j}>{part}</span>
            ),
          )}
        </p>
      ))}
    </>
  );
}

function Steps({ steps }: { steps: AgentStep[] }) {
  const [open, setOpen] = useState(false);
  if (steps.length === 0) return null;
  return (
    <div className="mt-2" data-testid="agent-steps">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1 text-[11px] font-medium text-apple-subtext hover:text-apple-ink"
        data-testid="agent-steps-toggle"
      >
        {open ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
        How I got there ({steps.length} {steps.length === 1 ? "step" : "steps"})
      </button>
      {open && (
        <ol className="mt-2 space-y-2 border-l border-apple-divider pl-3">
          {steps.map((step, i) => (
            <li key={i} className="text-xs" data-testid="agent-step">
              <p className="italic text-apple-subtext">{step.thought}</p>
              <p className="mt-1 flex items-center gap-1.5 font-medium text-apple-ink">
                <Wrench className="h-3 w-3 text-apple-blue" />
                {TOOL_LABELS[step.tool] ?? step.tool}
                {Object.keys(step.input).length > 0 && (
                  <code className="rounded bg-apple-bg px-1.5 py-0.5 text-[10px] font-normal text-apple-subtext">
                    {Object.entries(step.input)
                      .map(([k, v]) => `${k}: ${String(v).slice(0, 60)}`)
                      .join(", ")}
                  </code>
                )}
              </p>
              <p className="mt-1 whitespace-pre-wrap text-apple-subtext">{step.observation}</p>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function Message({
  message,
  onOpenPost,
  onJump,
}: {
  message: ChatMessage;
  onOpenPost: (id: number) => void;
  onJump: (section: "topic-proposals" | "content-plan") => void;
}) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end" data-testid="chat-message-user">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-apple-blue px-3.5 py-2 text-sm text-white whitespace-pre-wrap">
          {message.text}
        </div>
      </div>
    );
  }
  const { refs } = message;
  return (
    <div className="flex gap-2.5" data-testid="chat-message-assistant">
      <span className="mt-0.5 flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full bg-apple-blue/10">
        <Sparkles className="h-3.5 w-3.5 text-apple-blue" />
      </span>
      <div className="min-w-0 max-w-[90%] text-sm text-apple-ink">
        <RichText text={message.text} />
        {(refs.posts.length > 0 || refs.topics.length > 0 || refs.slots.length > 0) && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {refs.posts.map((id) => (
              <button
                key={id}
                type="button"
                onClick={() => onOpenPost(id)}
                data-testid="chat-open-post"
                className="flex items-center gap-1 rounded-full border border-apple-divider bg-white px-2.5 py-1 text-xs font-medium text-apple-blue hover:bg-apple-bg"
              >
                <FileText className="h-3 w-3" /> Open post
              </button>
            ))}
            {refs.topics.length > 0 && (
              <button
                type="button"
                onClick={() => onJump("topic-proposals")}
                data-testid="chat-see-topics"
                className="rounded-full border border-apple-divider bg-white px-2.5 py-1 text-xs font-medium text-apple-blue hover:bg-apple-bg"
              >
                See {refs.topics.length} suggested {refs.topics.length === 1 ? "topic" : "topics"}
              </button>
            )}
            {refs.slots.length > 0 && (
              <button
                type="button"
                onClick={() => onJump("content-plan")}
                data-testid="chat-see-plan"
                className="rounded-full border border-apple-divider bg-white px-2.5 py-1 text-xs font-medium text-apple-blue hover:bg-apple-bg"
              >
                See the plan
              </button>
            )}
          </div>
        )}
        <Steps steps={message.steps} />
      </div>
    </div>
  );
}

export function ContentChat({
  openPost,
  onOpenPost,
}: {
  openPost: ContentPost | undefined;
  onOpenPost: (id: number) => void;
}) {
  const qc = useQueryClient();
  const [activeId, setActiveId] = useState<number | null>(null);
  const [text, setText] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const { data: chats = [] } = useQuery({ queryKey: queryKeys.chats, queryFn: api.chats.list });
  const { data: chat } = useQuery({
    queryKey: activeId ? queryKeys.chat(activeId) : ["content", "chats", "none"],
    queryFn: () => api.chats.get(activeId as number),
    enabled: activeId !== null,
  });

  const send = useMutation({
    mutationKey: ["activity", "Working on content"], mutationFn: (message: string) =>
      activeId === null ? api.chats.start(message, openPost?.id) : api.chats.send(activeId, message, openPost?.id),
    onMutate: (message) => setPending(message),
    onSuccess: (result: Chat) => {
      qc.setQueryData(queryKeys.chat(result.id), result);
      setActiveId(result.id);
      // The reply may have made posts, topics or slots: refresh the page around the chat.
      qc.invalidateQueries({ queryKey: queryKeys.content });
    },
    onSettled: () => setPending(null),
  });

  const remove = useMutation({
    mutationFn: (id: number) => api.chats.remove(id),
    onSuccess: (_, id) => {
      if (id === activeId) setActiveId(null);
      qc.invalidateQueries({ queryKey: queryKeys.chats });
    },
  });

  const messages = activeId !== null ? (chat?.messages ?? []) : [];

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length, pending]);

  function submit(message: string) {
    const clean = message.trim();
    if (!clean || send.isPending) return;
    setText("");
    send.mutate(clean);
  }

  function jump(section: string) {
    document.getElementById(section)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <div className="apple-card overflow-hidden" data-testid="content-chat">
      <div className="flex items-center gap-2 border-b border-apple-divider/60 px-5 py-3">
        <Sparkles className="h-4 w-4 text-apple-blue" />
        <h3 className="text-sm font-semibold text-apple-ink">Content assistant</h3>
        <span className="hidden text-xs text-apple-subtext sm:inline">Drafts only. You approve everything.</span>
        <button
          type="button"
          onClick={() => setActiveId(null)}
          data-testid="chat-new"
          className="ml-auto flex items-center gap-1 rounded-apple-input px-2.5 py-1.5 text-xs font-medium text-apple-blue hover:bg-apple-bg"
        >
          <MessageSquarePlus className="h-3.5 w-3.5" /> New chat
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[220px_minmax(0,1fr)]">
        <aside className="hidden border-r border-apple-divider/60 lg:block" data-testid="chat-list">
          {chats.length === 0 ? (
            <p className="px-4 py-4 text-xs text-apple-subtext">Your chats will appear here.</p>
          ) : (
            <ul className="max-h-[440px] overflow-y-auto py-1">
              {chats.map((c) => (
                <li key={c.id} className="group flex items-center">
                  <button
                    type="button"
                    onClick={() => setActiveId(c.id)}
                    data-testid="chat-row"
                    className={cn(
                      "min-w-0 flex-1 px-4 py-2 text-left",
                      c.id === activeId ? "bg-apple-blue/5" : "hover:bg-apple-bg",
                    )}
                  >
                    <p className="truncate text-xs font-medium text-apple-ink">{c.title}</p>
                    <p className="text-[10px] text-apple-subtext">{formatDate(c.updated_at)}</p>
                  </button>
                  <button
                    type="button"
                    onClick={() => remove.mutate(c.id)}
                    aria-label={`Delete chat ${c.title}`}
                    data-testid="chat-delete"
                    className="px-2 text-apple-subtext opacity-0 hover:text-apple-red group-hover:opacity-100 focus:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        <div className="flex min-h-[320px] min-w-0 flex-col">
          {chats.length > 0 && (
            <select
              value={activeId ?? ""}
              onChange={(e) => setActiveId(e.target.value ? Number(e.target.value) : null)}
              className="m-3 mb-0 min-w-0 truncate rounded-apple-input border border-apple-divider bg-apple-bg px-3 py-2 text-sm lg:hidden"
              data-testid="chat-picker"
            >
              <option value="">New chat</option>
              {chats.map((c) => (
                <option key={c.id} value={c.id}>{c.title}</option>
              ))}
            </select>
          )}

          <div className="max-h-[440px] flex-1 space-y-4 overflow-y-auto px-5 py-4" data-testid="chat-messages">
            {messages.length === 0 && !pending && (
              <div className="py-6 text-center">
                <p className="text-sm text-apple-ink">What should we work on?</p>
                <p className="mt-1 text-xs text-apple-subtext">
                  Ask for topics, a draft, edits to the open post, a calendar plan, or social posts.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => submit(s)}
                      data-testid="chat-suggestion"
                      className="rounded-full border border-apple-divider bg-white px-3 py-1.5 text-xs text-apple-ink hover:bg-apple-bg"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m) => (
              <Message key={m.id} message={m} onOpenPost={onOpenPost} onJump={jump} />
            ))}
            {pending && (
              <>
                <div className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-br-md bg-apple-blue/80 px-3.5 py-2 text-sm text-white whitespace-pre-wrap">
                    {pending}
                  </div>
                </div>
                <p className="flex items-center gap-2 text-xs text-apple-subtext" data-testid="chat-thinking">
                  <Sparkles className="h-3.5 w-3.5 animate-pulse text-apple-blue" />
                  Thinking and working… research and drafts can take up to a minute.
                </p>
              </>
            )}
            {send.error && (
              <p className="text-xs text-apple-red" data-testid="chat-error">{(send.error as Error).message}</p>
            )}
            <div ref={bottom} />
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              submit(text);
            }}
            className="border-t border-apple-divider/60 px-4 py-3"
          >
            {openPost && (
              <p className="mb-2 truncate text-[11px] text-apple-subtext" data-testid="chat-context">
                &ldquo;This post&rdquo; means: <span className="font-medium text-apple-ink">{openPost.title}</span>
              </p>
            )}
            <div className="flex items-end gap-2">
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    submit(text);
                  }
                }}
                rows={1}
                placeholder="Ask the assistant…"
                data-testid="chat-input"
                className="max-h-32 min-h-[40px] flex-1 resize-none rounded-apple-input border border-apple-divider bg-apple-bg px-3 py-2 text-sm text-apple-ink"
              />
              <button
                type="submit"
                disabled={!text.trim() || send.isPending}
                aria-label="Send"
                data-testid="chat-send"
                className="flex h-10 w-10 items-center justify-center rounded-apple-input bg-apple-blue text-white shadow-apple-button disabled:opacity-40"
              >
                <Send className="h-4 w-4" />
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
