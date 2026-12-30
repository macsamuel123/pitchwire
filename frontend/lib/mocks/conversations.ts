import type { Conversation } from "@/lib/types";

const DAY = 86_400_000;
const ago = (days: number) => new Date(Date.now() - days * DAY).toISOString();

/** Mock conversations for the Outreach inbox (M61): one per sent lead, across the stages. */
export const MOCK_CONVERSATIONS: Conversation[] = [
  {
    lead_id: 101,
    company_name: "Northwind Robotics",
    contact_name: "Priya Shah",
    contact_email: "priya@northwind.example",
    stage: "replied",
    draft_reply:
      "Hi Priya,\n\nGlad it landed. The quickest way to show value is a 20-minute look at one workflow " +
      "you'd want an agent to own, then I map what it touches and where it could leak.\n\n" +
      "Does Thursday or Friday suit you?\n\nFortune",
    last_message_at: ago(0),
    last_message_snippet: "This is interesting — can you tell me more about how it would work for us?",
    thread: [
      {
        id: 1,
        direction: "out",
        author: "Fortune",
        body: "Saw you just raised your seed and are shipping an AI support agent. I help teams make those agents safe to put in front of customers. Worth a short call?",
        at: ago(3),
      },
      {
        id: 2,
        direction: "in",
        author: "Priya Shah",
        body: "This is interesting — can you tell me more about how it would work for us?",
        at: ago(0),
      },
    ],
  },
  {
    lead_id: 102,
    company_name: "Beacon Analytics",
    contact_name: "Marco Reyes",
    contact_email: "marco@beacon.example",
    stage: "meeting_booked",
    draft_reply: null,
    last_message_at: ago(1),
    last_message_snippet: "Booked you in for Tuesday 10am. Looking forward to it.",
    thread: [
      { id: 1, direction: "out", author: "Fortune", body: "…", at: ago(5) },
      { id: 2, direction: "in", author: "Marco Reyes", body: "Let's talk. Here's my calendar link.", at: ago(2) },
      { id: 3, direction: "out", author: "Fortune", body: "Booked you in for Tuesday 10am. Looking forward to it.", at: ago(1) },
    ],
  },
  {
    lead_id: 103,
    company_name: "Tideline AI",
    contact_name: "Dana Okoro",
    contact_email: "dana@tideline.example",
    stage: "in_conversation",
    draft_reply:
      "Hi Dana,\n\nShort version: I run a fixed-scope test (prompt injection, data-leak, permissions), " +
      "you get a report plus attack tests that live in your CI. Usually 2–3 weeks.\n\nWant the one-page scope?\n\nFortune",
    last_message_at: ago(1),
    last_message_snippet: "What would the engagement look like, and roughly what does it cost?",
    thread: [
      { id: 1, direction: "out", author: "Fortune", body: "…", at: ago(6) },
      { id: 2, direction: "in", author: "Dana Okoro", body: "What would the engagement look like, and roughly what does it cost?", at: ago(1) },
    ],
  },
  {
    lead_id: 104,
    company_name: "Harbor Freight Data",
    contact_name: "Sam Lund",
    contact_email: "sam@harborfreight.example",
    stage: "sent",
    draft_reply: null,
    last_message_at: ago(2),
    last_message_snippet: "Pitch sent. Follow-up 1 of 2 scheduled.",
    thread: [
      { id: 1, direction: "out", author: "Fortune", body: "First pitch about securing their new pricing agent.", at: ago(2) },
    ],
  },
  {
    lead_id: 105,
    company_name: "Cedar Labs",
    contact_name: "Rowan Pitt",
    contact_email: "rowan@cedarlabs.example",
    stage: "won",
    draft_reply: null,
    last_message_at: ago(8),
    last_message_snippet: "Signed — starting the agent security review next week.",
    thread: [
      { id: 1, direction: "in", author: "Rowan Pitt", body: "Signed — starting the agent security review next week.", at: ago(8) },
    ],
  },
  {
    lead_id: 106,
    company_name: "Quill Freight",
    contact_name: "Alex Mba",
    contact_email: "alex@quill.example",
    stage: "no_reply",
    draft_reply: null,
    last_message_at: ago(15),
    last_message_snippet: "No reply after 2 follow-ups. Archived.",
    thread: [
      { id: 1, direction: "out", author: "Fortune", body: "Pitch, then two follow-ups over two weeks. No reply.", at: ago(15) },
    ],
  },
];
