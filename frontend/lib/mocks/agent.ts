/**
 * A scripted stand-in for the content assistant (M44) on mock data. It picks a tool from the
 * words in the message, so a click-through shows the same reason → act → observe trace and the
 * same "Open" buttons as the real agent, without calling any model.
 */
import type { AgentStep, ChatRefs, ContentPost } from "../types";

export interface MockTools {
  latestPost: () => ContentPost | undefined;
  post: (id: number) => ContentPost | undefined;
  draft: (topic?: string) => Promise<ContentPost>;
  rewrite: (id: number, instructions: string) => Promise<ContentPost>;
  proposeTopics: () => Promise<{ id: number; topic: string }[]>;
  plan: (count: number) => Promise<{ id: number; headline: string; due_on: string }[]>;
  social: (postId: number) => Promise<{ id: number }>;
  script: (postId: number) => Promise<{ id: number }>;
}

export const emptyRefs = (): ChatRefs => ({ posts: [], topics: [], slots: [], social: [], media: [] });

export async function mockAgent(
  message: string,
  openPostId: number | null,
  tools: MockTools,
): Promise<{ text: string; steps: AgentStep[]; refs: ChatRefs }> {
  const m = message.toLowerCase();
  const refs = emptyRefs();
  const steps: AgentStep[] = [];
  const target = (openPostId !== null && tools.post(openPostId)) || tools.latestPost();

  const wantsDraft = /^(please\s+)?(draft|write)\b/.test(m);

  if (!wantsDraft && /topic|idea|research/.test(m)) {
    const topics = await tools.proposeTopics();
    refs.topics = topics.map((t) => t.id);
    steps.push({
      thought: "They want fresh topics, so I'll research what buyers are asking about.",
      tool: "research_topics",
      input: {},
      observation: `Proposed ${topics.length} topics: ${topics.map((t) => t.topic).join("; ")}`,
    });
    return {
      text: `I found ${topics.length} new topic ideas with sources. They're waiting in **Suggested topics** below; accept the ones you like and I'll write from them.`,
      steps,
      refs,
    };
  }

  if (!wantsDraft && /plan|calendar|schedule|weeks/.test(m)) {
    const count = Number(m.match(/(\d+)\s*(week|post|slot)/)?.[1] ?? 4);
    const slots = await tools.plan(count);
    refs.slots = slots.map((s) => s.id);
    steps.push({
      thought: `A calendar request. I'll propose ${count} dated headlines for approval.`,
      tool: "plan_calendar",
      input: { count },
      observation: slots.map((s) => `${s.due_on}: ${s.headline}`).join("\n"),
    });
    return {
      text: `Here's a plan for the next ${count} slots. Approve, edit or drop each one in the **Plan** card; nothing gets written until you approve a slot.`,
      steps,
      refs,
    };
  }

  if (/linkedin|social|facebook|tweet/.test(m) && target) {
    const row = await tools.social(target.id);
    refs.social = [row.id];
    refs.posts = [target.id];
    steps.push({
      thought: `They want social posts from "${target.title}".`,
      tool: "draft_social",
      input: { post_id: target.id },
      observation: `Drafted social post #${row.id} for review.`,
    });
    return { text: `I drafted a social post from **${target.title}**. It's under the post, waiting for your approval.`, steps, refs };
  }

  if (/script|narrat|audio|video/.test(m) && target) {
    const row = await tools.script(target.id);
    refs.media = [row.id];
    refs.posts = [target.id];
    steps.push({
      thought: `A narration script for "${target.title}".`,
      tool: "draft_script",
      input: { post_id: target.id },
      observation: `Drafted script #${row.id}.`,
    });
    return { text: `The narration script for **${target.title}** is ready to review under the post.`, steps, refs };
  }

  if (!wantsDraft && /shorter|longer|rewrite|edit|tone|punchier|add|remove|change|this post/.test(m) && target) {
    steps.push({
      thought: "They're asking for changes, so I'll read the post they have open first.",
      tool: "read_post",
      input: { post_id: target.id },
      observation: `"${target.title}" (${target.body_markdown.split(/\s+/).length} words, ${target.status}).`,
    });
    const updated = await tools.rewrite(target.id, message);
    refs.posts = [updated.id];
    steps.push({
      thought: "I'll make that change and keep everything else.",
      tool: "rewrite_post",
      input: { post_id: target.id, instructions: message },
      observation: "Saved the new version as a draft for review.",
    });
    return { text: `Done. I updated **${updated.title}**. It's back to draft, so review it in the editor before approving.`, steps, refs };
  }

  const topic = message.replace(/^(please\s+)?(draft|write)( me)?( a)?( blog)?( post)?( on| about)?/i, "").trim();
  const useNext = !topic || /next topic/i.test(message);
  const post = await tools.draft(useNext ? undefined : topic);
  refs.posts = [post.id];
  steps.push({
    thought: useNext ? "No topic given, so I'll take the next one in the calendar." : `They named a topic: "${topic}".`,
    tool: "draft_post",
    input: useNext ? {} : { topic },
    observation: `Draft #${post.id} "${post.title}" saved.`,
  });
  return {
    text: `I drafted **${post.title}**. Open it to read and edit; ask me for changes like "make it shorter" or "add a stat to the intro".`,
    steps,
    refs,
  };
}
