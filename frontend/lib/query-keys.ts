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
  assessments: {
    maturity: {
      all: ["assessments", "maturity"] as const,
      byLead: (leadId: number) => ["assessments", "maturity", leadId] as const,
      gaps: (leadId: number) => ["assessments", "maturity", leadId, "gaps"] as const,
    },
    aiReadiness: {
      all: ["assessments", "ai-readiness"] as const,
      byLead: (leadId: number) => ["assessments", "ai-readiness", leadId] as const,
    },
  },
  spend: ["spend"] as const,
  media: {
    videos: (leadId: number) => ["media", "videos", leadId] as const,
    decks: (leadId: number) => ["media", "decks", leadId] as const,
  },
};
