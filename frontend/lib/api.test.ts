import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/** Sample arguments for every api function, keyed by "group.fn". */
const ARGS: Record<string, unknown[]> = {
  "leads.list": [],
  "leads.stats": [],
  "leads.get": [1],
  "leads.create": [{ company_name: "Northwind Freight Example", job_title: "Data Analyst" }],
  "leads.score": [2],
  "leads.importCsv": [new File(["company_name,company_domain\nAcme Example,acme.example\n"], "leads.csv")],
  "leads.verifyEmail": [4],
  "leads.sequence": [6],
  "leads.research": [1],
  "leads.approveResearch": [1, { removed_claims: [0] }],
  "leads.rejectResearch": [1],
  "leads.rerunResearch": [1],
  "leads.stopSequence": [1],
  "outreach.followups": [],
  "outreach.replies": [],
  "outreach.unreadReplies": [],
  "outreach.setReplyCategory": [201, "not_now"],
  "outreach.markReplyRead": [201],
  "outreach.pollInbox": [],
  "outreach.followupPreview": [],
  "outreach.runFollowups": [],
  "outreach.updateFollowup": [101, "Hi"],
  "outreach.approveFollowup": [101],
  "outreach.approveAllFollowups": [],
  "leads.retryStage": [2, "contact"],
  "outreach.complianceCheck": [1, "a@b.example", "Hello"],
  "leads.approve": [1],
  "leads.reject": [2, "Not a fit"],
  "leads.setEvalLabel": [2, { expected_tier: "Developing", expected_signal: "WAREHOUSE_ANALYTICS" }],
  "leads.delete": [3],
  "pitch.generate": [1],
  "contacts.get": [1],
  "contacts.enrich": [1],
  "scraper.fetchJob": ["https://jobs.example/1"],
  "scraper.run": [],
  "scraper.getRun": [1],
  "noiseGate.log": [],
  "scraper.status": [],
  "scraper.getQueries": [],
  "scraper.setQueries": [["analyst"]],
  "scraper.webLanes": [],
  "scraper.runWebLanes": [],
  "conversations.list": [],
  "conversations.get": [101],
  "conversations.approveReply": [101, "ok"],
  "conversations.setStage": [101, "won"],
  "outreach.list": [],
  "outreach.sendPitch": [1, "jane@client.example", "Hello"],
  "decks.create": [1],
  "decks.list": [1],
  "decks.upload": [1, new File(["deck"], "deck.pdf")],
  "config.get": [],
  "spend.get": [],
  "blacklist.add": ["Example Staffing"],
  "blacklist.list": [],
  "blacklist.remove": [1],
  "noiseGate.rules": [],
  "overview.get": [],
  "settings.get": [],
  "settings.update": ["brand", { app_name: "Acme Growth", logo_url: "", accent: "teal" }],
  "settings.completeSetup": [],
  "connections.list": [],
  "connections.save": ["hunter", { HUNTER_API_KEY: "demo-key-1234" }],
  "connections.remove": ["hunter"],
  "connections.test": ["anthropic"],
  "capabilities.list": [],
  "capabilities.create": [
    {
      asset_name: "Example",
      description: "Example",
      tech_tags: [],
      asset_type: "case_study",
      url: "https://example.com",
      signal_match: [],
      client_industry: "Retail",
    },
  ],
  "capabilities.update": [
    1,
    {
      asset_name: "Example",
      description: "Example",
      tech_tags: [],
      asset_type: "case_study",
      url: "https://example.com",
      signal_match: [],
      client_industry: "Retail",
    },
  ],
  "capabilities.delete": [1],
  "content.calendar": [],
  "content.draft": ["A topic"],
  "content.update": [1, { title: "t", summary: "s", body_markdown: "b" }],
  "content.approve": [1],
  "content.reject": [2],
  "content.publish": [1],
  "content.unpublish": [1],
  "content.check": [1],
  "content.proposeTopics": [],
  "content.acceptTopic": [1],
  "content.rejectTopic": [2],
  "content.plan": [2],
  "content.editSlot": [1, { headline: "h", angle: "a", due_on: "2026-12-28" }],
  "content.approveSlot": [1],
  "content.rejectSlot": [3],
  "content.writeSlot": [1],
  "content.draftSocial": [1],
  "content.editSocial": [1, "Edited social text."],
  "content.approveSocial": [1],
  "content.rejectSocial": [2],
  "content.postSocial": [1],
  "content.draftNarration": [1],
  "content.editNarration": [1, "An edited script."],
  "content.approveNarration": [1],
  "content.rejectNarration": [2],
  "content.produceMedia": [1],
  "content.approveVideo": [1],
  "signals.recent": [],
  "signals.forLead": [1],
  "signals.refresh": [],
  "signals.feed": [{}],
  "signals.importEngagers": ["name,company\nA Person,Example Co"],
  "signals.engagerWebhook": [],
  "signals.createEngagerWebhook": [],
  "signals.removeEngagerWebhook": [],
  "guard.list": [],
  "guard.allow": [3],
  "guard.block": [2],
  "leads.runResearch": [2],
  "dms.forLead": [1],
  "dms.draft": [1],
  "dms.edit": [1, "Hi there"],
  "dms.markSent": [1],
  "signals.addToPipeline": [7],
  "signals.dismiss": [6],
  "chats.start": ["Draft a post on the next topic", null],
  "chats.send": [1, "Make it shorter", null],
  "chats.get": [1],
  "chats.list": [],
  "chats.remove": [1],
};

describe("api in mock mode", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.stubEnv("NEXT_PUBLIC_USE_MOCKS", "1");
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("M3-C1: every exported api function resolves without calling fetch", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const { api, USE_MOCKS } = await import("./api");
    expect(USE_MOCKS).toBe(true);

    const called: string[] = [];
    for (const [group, fns] of Object.entries(api)) {
      for (const [name, fn] of Object.entries(fns as Record<string, (...a: unknown[]) => Promise<unknown>>)) {
        const key = `${group}.${name}`;
        expect(ARGS, `add sample args for ${key}`).toHaveProperty(key);
        await fn(...ARGS[key]); // rejects (and fails the test) if the mock throws
        called.push(key);
      }
    }

    expect(called.sort()).toEqual(Object.keys(ARGS).sort());
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("M3-C1: mutations are visible to later reads", async () => {
    const { api } = await import("./api");
    await api.leads.approve(1);
    expect((await api.leads.get(1)).status).toBe("APPROVED");
  });
});

describe("api in live mode", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("uses fetch when mocks are off", async () => {
    vi.resetModules();
    vi.stubEnv("NEXT_PUBLIC_USE_MOCKS", "");
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify([]), { status: 200 }));
    const { api, USE_MOCKS } = await import("./api");
    expect(USE_MOCKS).toBe(false);
    await api.leads.list();
    expect(fetchSpy).toHaveBeenCalledOnce();
  });
});
