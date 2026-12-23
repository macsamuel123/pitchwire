export const queryKeys = {
  leads: {
    all: ["leads"] as const,
    list: (status?: string) => ["leads", "list", status] as const,
    detail: (id: number) => ["leads", "detail", id] as const,
    stats: ["leads", "stats"] as const,
  },
  capabilities: {
    all: ["capabilities"] as const,
    detail: (id: number) => ["capabilities", "detail", id] as const,
    similar: (id: number) => ["capabilities", "similar", id] as const,
    search: (query: string) => ["capabilities", "search", query] as const,
  },
  outreach: {
    all: ["outreach"] as const,
    detail: (id: number) => ["outreach", "detail", id] as const,
    sequences: ["outreach", "sequences"] as const,
  },
  contacts: {
    detail: (leadId: number) => ["contacts", "lead", leadId] as const,
    all: ["contacts"] as const,
  },
  scraper: {
    run: (id: number) => ["scraper", "run", id] as const,
    status: ["scraper", "status"] as const,
    queries: ["scraper", "queries"] as const,
  },
  spend: ["spend"] as const,
  content: ["content"] as const,
  chats: ["content", "chats"] as const,
  signals: ["signals"] as const,
  leadSignals: (id: number) => ["signals", "lead", id] as const,
  leadDm: (id: number) => ["dms", "lead", id] as const,
  chat: (id: number) => ["content", "chats", id] as const,
  overview: ["overview"] as const,
  blacklist: ["blacklist"] as const,
  noiseGateRules: ["noise-gate", "rules"] as const,
  config: ["config", "public"] as const,
  settings: ["settings"] as const,
  connections: ["connections"] as const,
  media: {
    decks: (leadId: number) => ["media", "decks", leadId] as const,
  },
};
