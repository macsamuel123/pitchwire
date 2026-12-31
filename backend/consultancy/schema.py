"""Pydantic v2 models for the five consultancy config files (M6).

Every model rejects unknown keys, so a typo in a config file fails loudly instead of being
ignored. Rules that span several files (signal keys, colour tokens, template variables,
regions) are checked by ``consultancy.loader``.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

IsoCountry = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
SignalKey = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]*$")]
RegionKey = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]*$")]
NonEmpty = Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ── company.yaml ──────────────────────────────────────────────────────────────


class Sender(Strict):
    name: NonEmpty
    email: Annotated[str, StringConstraints(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    postal_address: NonEmpty


class Matching(Strict):
    top_n: int = Field(default=3, ge=1, le=20)


class FollowupStep(Strict):
    after_business_days: int = Field(ge=1, le=30)
    # Optional link added to the end of this follow-up exactly as written (a demo video, say),
    # with a few words telling the writer what it is. The model never writes the URL itself.
    link: str = Field(default="", pattern=r"^(https://\S+)?$")
    link_note: str = ""

    @model_validator(mode="after")
    def _note_with_link(self) -> FollowupStep:
        if self.link and not self.link_note.strip():
            raise ValueError("link_note: say what the link is (for example 'a 40-second demo')")
        return self


class OutreachSettings(Strict):
    # Up to three follow-ups after the first email, each a number of business days after the
    # previous email (M21). An empty list means no follow-ups.
    followups: list[FollowupStep] = Field(default=[], max_length=3)
    # True: every follow-up waits in the queue for a human. False: sent when due.
    require_approval: bool = True
    # An out-of-office reply holds the next follow-up this many business days (M22).
    out_of_office_delay_business_days: int = Field(default=5, ge=1, le=30)
    # Stop chasing a lead this many calendar days after the first email when it hasn't replied,
    # and mark it no_reply (M66). null (the default) means no ceiling: only the configured
    # follow-ups bound the sequence. Set it to opt in to an absolute cut-off.
    max_followup_days: int | None = Field(default=None, ge=1, le=365)


class PublishSettings(Strict):
    # M25: approved posts are written to this table in the site's own Postgres database
    # (Supabase included), reached through the PUBLISH_DATABASE_URL secret.
    enabled: bool = False
    table: str = Field(default="blog_posts", pattern=r"^[a-z_][a-z0-9_]{0,62}$")
    # Where a published post can be read, with {slug} filled in. Empty: no link is shown.
    url_template: str = ""

    @model_validator(mode="after")
    def _slug_in_template(self) -> PublishSettings:
        if self.url_template and "{slug}" not in self.url_template:
            raise ValueError("url_template must contain {slug}")
        return self


class ContentResearchSettings(Strict):
    # M26: web searches (market, competitors) whose results the model reads to propose topics.
    # Proposals wait in a backlog until a person accepts them.
    enabled: bool = False
    queries: list[NonEmpty] = Field(default=[], max_length=5)
    proposals_per_run: int = Field(default=5, ge=1, le=10)

    @model_validator(mode="after")
    def _queries_when_enabled(self) -> ContentResearchSettings:
        if self.enabled and not self.queries:
            raise ValueError("queries: at least one search query is required when research is on")
        return self


SocialPlatform = Literal["linkedin", "facebook", "twitter", "bluesky", "threads"]


class SocialSettings(Strict):
    # M28: approved posts become social posts, approved again, then posted through one
    # posting service (AYRSHARE_API_KEY). The company links its own accounts there.
    enabled: bool = False
    platforms: list[SocialPlatform] = []

    @model_validator(mode="after")
    def _platforms_when_enabled(self) -> SocialSettings:
        if self.enabled and not self.platforms:
            raise ValueError("platforms: at least one platform is required when social is on")
        _no_duplicates(list(self.platforms), "platforms")
        return self


class MediaSettings(Strict):
    # M29: an approved narration script becomes audio (ElevenLabs, ELEVENLABS_API_KEY) and a
    # simple video made locally: a title card with the narration.
    enabled: bool = False
    voice_id: str = ""
    model_id: str = ""
    words: int = Field(default=180, ge=60, le=400)

    @model_validator(mode="after")
    def _voice_when_enabled(self) -> MediaSettings:
        if self.enabled and (not self.voice_id.strip() or not self.model_id.strip()):
            raise ValueError("voice_id and model_id are required when media is on")
        return self


class ContentSettings(Strict):
    # The content calendar (M24): blog posts drafted from these topics, approved by a person.
    enabled: bool = False
    # A new draft is due this many days after the newest one that wasn't rejected.
    cadence_days: int = Field(default=7, ge=1, le=60)
    # Who the posts are for, in plain words ("operations managers at guard companies").
    audience: str = ""
    topics: list[NonEmpty] = []
    length_words: int = Field(default=700, ge=200, le=2000)
    publish: PublishSettings = Field(default_factory=lambda: PublishSettings())
    research: ContentResearchSettings = Field(default_factory=lambda: ContentResearchSettings())
    # M26: a second model pass flags unsupported claims in each new draft before review.
    verify: bool = True
    # M27: true means the schedule writes only calendar slots whose date and headline a person
    # approved. False keeps the M24 behaviour (a draft on the next topic when one is due).
    require_plan_approval: bool = True
    social: SocialSettings = Field(default_factory=lambda: SocialSettings())
    media: MediaSettings = Field(default_factory=lambda: MediaSettings())

    @model_validator(mode="after")
    def _topics_when_enabled(self) -> ContentSettings:
        if self.enabled and not self.topics:
            raise ValueError("topics: at least one topic is required when content is enabled")
        _no_duplicates(list(self.topics), "topics")
        return self


# A logo is a small image as a data URL (stored with the settings) or an https URL.
LOGO_PATTERN = r"^(data:image/(png|jpeg|webp|svg\+xml);base64,[A-Za-z0-9+/=]+|https://\S+)?$"
MAX_LOGO_CHARS = 1_400_000  # about 1 MB once base64-encoded


ModelTierName = Literal["fast", "default"]


class GuardSettings(Strict):
    # M55: untrusted text (postings, replies, news, web pages, engager lists) is screened for
    # prompt-injection attempts before any model sees it. A score at or over block_score holds
    # the call for a person.
    enabled: bool = True
    block_score: int = Field(default=3, ge=1, le=20)


class Routing(Strict):
    # M55: which model tier each call uses. Text a person will send always gets the default
    # tier; a fast call with a very long prompt is moved up; features can be pinned.
    long_input_chars: int = Field(default=24_000, ge=1_000)
    person_facing: list[NonEmpty] = Field(
        default_factory=lambda: ["pitch", "followup", "linkedin_dm", "deck_html"]
    )
    features: dict[NonEmpty, ModelTierName] = {}
    guard: GuardSettings = Field(default_factory=lambda: GuardSettings())


class Brand(Strict):
    """How the dashboard and pitch decks look (M33): product name, logo and accent token."""

    app_name: Annotated[
        str, StringConstraints(min_length=1, max_length=40, strip_whitespace=True)
    ] = "Pitchwire"
    logo_url: Annotated[str, StringConstraints(max_length=MAX_LOGO_CHARS, pattern=LOGO_PATTERN)] = (
        ""
    )
    accent: NonEmpty = "blue"


class Company(Strict):
    name: NonEmpty
    tagline: str = ""
    website: str = ""
    # A booking link (Cal.com, Calendly, …) offered in a drafted reply to a warm lead (M67).
    # Empty: the reply just proposes times in words.
    booking_url: str = ""
    sender: Sender
    services: list[NonEmpty] = []
    tone: str = ""
    # The ask every pitch ends with, in your words (for example "a free 30-day pilot on one
    # site"). Empty: the pitch uses its built-in call to action.
    call_to_action: str = ""
    region: IsoCountry
    banned_strings: list[NonEmpty] = []
    matching: Matching = Matching()
    outreach: OutreachSettings = OutreachSettings()
    content: ContentSettings = Field(default_factory=lambda: ContentSettings())
    brand: Brand = Field(default_factory=lambda: Brand())
    routing: Routing = Field(default_factory=lambda: Routing())


# ── case_studies.json ─────────────────────────────────────────────────────────


class CaseStudy(Strict):
    id: NonEmpty
    title: NonEmpty
    client: NonEmpty
    industry: NonEmpty
    challenge: NonEmpty
    solution: NonEmpty
    outcome: NonEmpty
    tags: list[NonEmpty] = []
    signal_match: list[SignalKey] = []
    url: NonEmpty


class EvalLead(Strict):
    """One labelled lead for the eval harness (M18): a fictional posting and the tier and signal
    a good run should give it. Labels are checked against the scoring and signal config when the
    eval runs and in ``make config-check``, so a later dashboard edit can't break the app."""

    id: NonEmpty
    company_name: NonEmpty
    job_title: NonEmpty
    job_description: str = ""
    company_domain: str | None = None
    expected_tier: NonEmpty
    expected_signal: SignalKey


class EvalSet(Strict):
    items: list[EvalLead]

    @model_validator(mode="after")
    def _unique_leads(self) -> EvalSet:
        seen: set[str] = set()
        postings: dict[tuple[str, str], str] = {}
        for lead in self.items:
            if lead.id in seen:
                raise ValueError(f"id {lead.id!r} is used twice")
            seen.add(lead.id)
            # The same posting under a new id would be counted twice and skew accuracy.
            key = (
                " ".join(lead.company_name.lower().split()),
                " ".join(lead.job_title.lower().split()),
            )
            if key in postings:
                raise ValueError(
                    f"{postings[key]!r} and {lead.id!r} are the same posting "
                    f"({lead.company_name}, {lead.job_title}); keep one"
                )
            postings[key] = lead.id
        return self


class CaseStudies(Strict):
    items: list[CaseStudy]

    @model_validator(mode="after")
    def _unique_ids(self) -> CaseStudies:
        _no_duplicates([c.id for c in self.items], "id")
        return self


# ── signals.yaml ──────────────────────────────────────────────────────────────


class SignalCategory(Strict):
    key: SignalKey
    label: NonEmpty
    color: NonEmpty
    keywords: list[NonEmpty] = []


class Relevance(Strict):
    min_description_matches: int = Field(default=1, ge=0)
    # When false (default), a posting whose title matches a configured job title is kept on its
    # own. When true, a title match is NOT enough: the posting must ALSO contain at least
    # ``min_description_matches`` of ``keywords``. Use it to require an ICP signal (e.g. "seed",
    # "series a") alongside the role, so a matching title at an off-niche employer is dropped.
    require_title_and_keywords: bool = False


class SearchRegion(Strict):
    country: IsoCountry
    location: NonEmpty


class Search(Strict):
    regions: list[SearchRegion] = Field(min_length=1)
    max_age_days: int = Field(default=14, ge=1, le=90)
    results_per_query: int = Field(default=20, ge=1, le=100)


class LlmLayer(Strict):
    enabled: bool = False
    min_confidence: float = Field(default=0.7, ge=0.0, le=1.0)


class NoiseGate(Strict):
    staffing_agencies: list[NonEmpty] = []
    recruiter_terms: list[NonEmpty] = []
    domain_patterns: list[NonEmpty] = []
    llm_layer: LlmLayer = LlmLayer()


ResearchTool = Literal["fetch_company_page", "search_web", "company_postings", "case_studies"]


class Research(Strict):
    # The account research agent (M23). Off unless a deployment turns it on.
    enabled: bool = False
    goal: str = ""  # the question every brief answers, in the consultancy's own words
    tools: list[ResearchTool] = Field(
        default=["fetch_company_page", "search_web", "company_postings", "case_studies"],
        min_length=1,
    )
    max_steps: int = Field(default=6, ge=1, le=10)
    # Research runs on tap: only when a person presses "Research this company". Set this to
    # also research, by itself, any lead whose buying-signal warmth reaches this number.
    auto_min_warmth: int | None = Field(default=None, ge=1, le=100)

    @model_validator(mode="after")
    def _goal_when_enabled(self) -> Research:
        if self.enabled and not self.goal.strip():
            raise ValueError("goal: required when research is enabled")
        _no_duplicates(list(self.tools), "tools")
        return self


class SignalKind(Strict):
    enabled: bool = True
    strength: int = Field(default=40, ge=1, le=100)


class BuyingSignals(Strict):
    """Buying signals beyond job postings (M49): funding, new leaders, new tech, company news."""

    enabled: bool = False
    half_life_days: int = Field(default=30, ge=1, le=365)
    max_age_days: int = Field(default=14, ge=1, le=90)
    job_posting: SignalKind = SignalKind(strength=40)
    funding: SignalKind = SignalKind(strength=60)
    leadership_hire: SignalKind = SignalKind(strength=50)
    tech_adoption: SignalKind = SignalKind(strength=45)
    company_news: SignalKind = SignalKind(strength=35)
    post_engagement: SignalKind = SignalKind(strength=55)
    # Google News queries (SerpApi) for funding, leadership hires and company news.
    news_queries: list[NonEmpty] = []
    # Words searched in SEC Form D filings (US funding); empty turns the SEC source off.
    form_d_keywords: list[NonEmpty] = []
    # The SEC asks every automated client to name itself with a contact address.
    sec_user_agent: str = ""
    # Technologies whose new adopters count as a signal (TheirStack); defaults to `technologies`.
    adoption_technologies: list[NonEmpty] = []
    max_items_per_source: int = Field(default=20, ge=1, le=100)

    def kind(self, name: str) -> SignalKind:
        value = getattr(self, name, None)
        return value if isinstance(value, SignalKind) else SignalKind(enabled=False)


class WebLane(Strict):
    """One web search lane (M60): queries run through web search, whose results a model turns
    into leads. ``engagement`` says what kind of lead it is: a contract role to apply for or a
    company to reach out to."""

    key: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=64)]
    label: NonEmpty
    engagement: Literal["contract", "outreach"]
    queries: list[NonEmpty] = Field(min_length=1)
    max_age_days: int = Field(default=10, ge=1, le=90)
    brief: str = ""  # what counts as a good lead for this lane, in plain words, for the model


class WebSearch(Strict):
    enabled: bool = False
    day_of_week: Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"] = "sun"
    hour_utc: int = Field(default=20, ge=0, le=23)
    results_per_query: int = Field(default=10, ge=1, le=20)
    max_leads_per_lane: int = Field(default=15, ge=1, le=50)
    location_rule: str = ""  # who the leads must be open to, e.g. contractors in Canada
    lanes: list[WebLane] = []

    @model_validator(mode="after")
    def _unique_lanes(self) -> WebSearch:
        _no_duplicates([lane.key for lane in self.lanes], "web_search.lanes.key")
        return self


class Signals(Strict):
    categories: list[SignalCategory] = Field(min_length=1)
    fallback_category: SignalKey
    technologies: list[NonEmpty] = []
    job_titles: list[NonEmpty] = Field(min_length=1)
    keywords: list[NonEmpty] = []
    relevance: Relevance = Relevance()
    search: Search
    excluded_companies: list[NonEmpty] = []
    competitors: list[NonEmpty] = []
    noise_gate: NoiseGate = NoiseGate()
    research: Research = Field(default_factory=lambda: Research())
    buying_signals: BuyingSignals = Field(default_factory=lambda: BuyingSignals())
    web_search: WebSearch = Field(default_factory=lambda: WebSearch())

    @model_validator(mode="after")
    def _categories_consistent(self) -> Signals:
        keys = [c.key for c in self.categories]
        _no_duplicates(keys, "categories.key")
        if self.fallback_category not in keys:
            raise ValueError(
                f"fallback_category: {self.fallback_category!r} is not one of the categories "
                f"({', '.join(keys)})"
            )
        return self

    def category_keys(self) -> set[str]:
        return {c.key for c in self.categories}


# ── scoring.yaml ──────────────────────────────────────────────────────────────


class Scale(Strict):
    min: int
    max: int

    @model_validator(mode="after")
    def _ordered(self) -> Scale:
        if self.max <= self.min:
            raise ValueError("scale.max: must be greater than scale.min")
        return self


class Dimension(Strict):
    key: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
    label: NonEmpty
    weight: float = Field(gt=0)
    rubric: NonEmpty


class Tier(Strict):
    min_total: int = Field(ge=0)
    label: NonEmpty


class Pack(Strict):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
    name: NonEmpty
    label: NonEmpty
    scale: Scale
    dimensions: list[Dimension] = Field(min_length=1)
    tiers: list[Tier] = Field(min_length=1)
    gap_threshold: int
    gap_recommendations: dict[str, NonEmpty] = {}

    @model_validator(mode="after")
    def _consistent(self) -> Pack:
        keys = [d.key for d in self.dimensions]
        _no_duplicates(keys, "dimensions.key")
        unknown = sorted(set(self.gap_recommendations) - set(keys))
        if unknown:
            raise ValueError(f"gap_recommendations: unknown dimensions: {', '.join(unknown)}")
        return self


class Scoring(Strict):
    active_pack: NonEmpty
    packs: list[Pack] = Field(min_length=1)

    @model_validator(mode="after")
    def _active_exists(self) -> Scoring:
        ids = [p.id for p in self.packs]
        _no_duplicates(ids, "packs.id")
        if self.active_pack not in ids:
            raise ValueError(
                f"active_pack: {self.active_pack!r} is not one of the packs ({', '.join(ids)})"
            )
        return self

    def active(self) -> Pack:
        return next(p for p in self.packs if p.id == self.active_pack)


# ── compliance.yaml ───────────────────────────────────────────────────────────


class NoParams(Strict):
    pass


class FooterTextParams(Strict):
    text: NonEmpty


class DailySendCapParams(Strict):
    max_per_day: int = Field(ge=1)


class ForbiddenPhrasesParams(Strict):
    phrases: list[NonEmpty] = Field(min_length=1)


class VerifiedEmailParams(Strict):
    # Which verification results count as safe to send to. "invalid" and "unknown" never do.
    allow: list[Literal["valid", "accept_all"]] = Field(default=["valid"], min_length=1)


class _Rule(Strict):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_.-]*$")]


class RequireSenderIdentity(_Rule):
    type: Literal["require_sender_identity"]
    params: NoParams = NoParams()


class RequireUnsubscribeLink(_Rule):
    type: Literal["require_unsubscribe_link"]
    params: NoParams = NoParams()


class RequireFooterText(_Rule):
    type: Literal["require_footer_text"]
    params: FooterTextParams


class Suppression(_Rule):
    type: Literal["suppression"]
    params: NoParams = NoParams()


class DailySendCap(_Rule):
    type: Literal["daily_send_cap"]
    params: DailySendCapParams


class ForbiddenPhrases(_Rule):
    type: Literal["forbidden_phrases"]
    params: ForbiddenPhrasesParams


class RequireVerifiedEmail(_Rule):
    type: Literal["require_verified_email"]
    params: VerifiedEmailParams = VerifiedEmailParams()


Rule = Annotated[
    RequireSenderIdentity
    | RequireUnsubscribeLink
    | RequireFooterText
    | Suppression
    | DailySendCap
    | ForbiddenPhrases
    | RequireVerifiedEmail,
    Field(discriminator="type"),
]


class Region(Strict):
    law: NonEmpty
    rules: list[Rule] = []


class AllowedProviders(Strict):
    llm: list[NonEmpty] = []
    enrichment: list[NonEmpty] = []
    observability: list[NonEmpty] = []
    publishing: list[NonEmpty] = []
    media: list[NonEmpty] = []


class Compliance(Strict):
    regions: dict[RegionKey, Region] = Field(min_length=1)
    region_membership: dict[IsoCountry, RegionKey] = {}
    footer_template: NonEmpty
    allowed_providers: AllowedProviders = AllowedProviders()
    unknown_region_policy: Literal["all_regions"] = "all_regions"

    @model_validator(mode="after")
    def _consistent(self) -> Compliance:
        _no_duplicates(
            [r.id for region in self.regions.values() for r in region.rules], "regions.*.rules.id"
        )
        for country, region in self.region_membership.items():
            if region not in self.regions:
                raise ValueError(
                    f"region_membership.{country}: {region!r} is not a defined region "
                    f"({', '.join(self.regions)})"
                )
        return self

    def region_for(self, country: str | None) -> str | None:
        """The region a country belongs to, or None when unknown or unmapped."""
        if not country:
            return None
        if country in self.region_membership:
            return self.region_membership[country]
        return country if country in self.regions else None


# ── helpers ───────────────────────────────────────────────────────────────────


def _no_duplicates(values: list[str], what: str) -> None:
    seen: set[str] = set()
    dupes = sorted({v for v in values if v in seen or seen.add(v)})  # type: ignore[func-returns-value]
    if dupes:
        raise ValueError(f"{what}: duplicate values: {', '.join(dupes)}")
