/**
 * The public landing page (M37): what Pitchwire is, how to use it and why, and that it's
 * open source. Signed-out visitors see it at "/" (the middleware rewrites to here); signed-in
 * users go straight to the dashboard. Set LANDING_PAGE=off to send visitors to /login instead.
 */
import Image from "next/image";
import Link from "next/link";
import {
  ArrowRight,
  BadgeCheck,
  Gauge,
  Github,
  Laptop,
  Mail,
  PenLine,
  Rocket,
  Scale,
  Search,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";

const REPO = process.env.NEXT_PUBLIC_REPO_URL || "https://github.com/macsamuel123/pitchwire";
const DOC = (name: string) => `${REPO}/blob/main/docs/${name}`;

const BENEFITS = [
  {
    icon: Search,
    title: "Find buyers before they shop around",
    body: "A company hiring for the problem you solve is a buyer. Pitchwire watches job boards for those signals, filters out recruiters and competitors, and scores each company against your own rubric.",
  },
  {
    icon: Sparkles,
    title: "Pitches that cite real proof",
    body: "It researches each company with sources, then drafts the email and a short deck around your most relevant case study. Every claim links to where it came from.",
  },
  {
    icon: ShieldCheck,
    title: "Compliance built in, not bolted on",
    body: "Before anything sends, the final email is checked against the anti-spam rules for both your region and theirs (CASL, CAN-SPAM, GDPR in the demo). One failing rule stops the send.",
  },
  {
    icon: Mail,
    title: "Follow-ups and replies handled",
    body: "Follow-ups are drafted when they're due. Replies are sorted so interested people come first, and a reply, bounce or unsubscribe ends the sequence on its own.",
  },
  {
    icon: PenLine,
    title: "Content that keeps you visible",
    body: "Plan a calendar, draft blog posts, social posts and narrated videos from your expertise. Each one waits for your approval before it goes anywhere.",
  },
  {
    icon: Gauge,
    title: "Costs capped before they happen",
    body: "Every AI call is priced at its worst case first. If it would pass your daily or per-run budget, it simply doesn't run.",
  },
];

const STEPS = [
  {
    title: "Set it up in five minutes",
    body: "Create the owner account and the setup wizard asks for your company, brand, sender and who you sell to. Add a case study or two.",
    image: "/landing/setup.png",
    alt: "The setup wizard asking for company details",
  },
  {
    title: "Pitchwire finds and scores leads",
    body: "It searches job boards (or imports your CSV), drops the noise and scores every company. You see a ranked pipeline, not a pile of postings.",
    image: "/landing/leads.png",
    alt: "The lead pipeline with scored leads",
  },
  {
    title: "Review the research and the draft",
    body: "Open a lead to read the cited research brief and the drafted pitch. Remove a claim, edit a line, or reject the lead.",
    image: "/landing/research.png",
    alt: "A research brief with a source under every claim",
  },
  {
    title: "Approve, and it checks before sending",
    body: "Approve the pitch and send. The compliance gate checks the final message for both regions and blocks anything that breaks a rule.",
    image: "/landing/compliance.png",
    alt: "A send blocked by the compliance gate",
    width: 460,
    height: 590,
  },
  {
    title: "Follow up and work the replies",
    body: "Approve follow-ups in one queue and see replies sorted by intent. Interested and referral replies are at the top.",
    image: "/landing/replies.png",
    alt: "The outreach page with replies sorted by intent",
  },
];

const AUDIENCE = [
  { title: "Consultancies", body: "Turn your case studies into a steady flow of qualified conversations." },
  { title: "Agencies", body: "Spot companies hiring for what you deliver, and pitch before they post an RFP." },
  { title: "B2B startups", body: "Run founder-led outbound and content without hiring a growth team yet." },
];

function Shot({ src, alt, priority = false, width = 1440, height = 900 }: {
  src: string; alt: string; priority?: boolean; width?: number; height?: number;
}) {
  const narrow = width < 800;
  return (
    <div className={narrow ? "mx-auto max-w-sm overflow-hidden rounded-2xl border border-apple-border bg-white shadow-apple-card" : "overflow-hidden rounded-2xl border border-apple-border bg-white shadow-apple-card"}>
      <Image src={src} alt={alt} width={width} height={height} className="h-auto w-full" priority={priority} />
    </div>
  );
}

export default function WelcomePage() {
  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-white text-apple-ink" data-testid="landing-page">
      {/* Nav */}
      <header className="sticky top-0 z-10 border-b border-apple-border/70 bg-white/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-5">
          <Link href="/welcome" className="flex items-center gap-2">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-apple-blue text-xs font-semibold text-white">P</span>
            <span className="text-sm font-semibold">Pitchwire</span>
          </Link>
          <nav className="hidden items-center gap-5 text-sm text-apple-subtext md:flex">
            <a href="#benefits" className="hover:text-apple-ink">Benefits</a>
            <a href="#how-it-works" className="hover:text-apple-ink">How it works</a>
            <a href="#open-source" className="hover:text-apple-ink">Open source</a>
            <a href="#get-started" className="hover:text-apple-ink">Get started</a>
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Link href="/login" className="rounded-apple-pill px-3 py-1.5 text-sm text-apple-ink hover:bg-apple-bg" data-testid="landing-sign-in">
              Sign in
            </Link>
            <Link
              href="/login?mode=signup"
              className="rounded-apple-pill bg-apple-blue px-4 py-1.5 text-sm font-medium text-white shadow-apple-button hover:bg-apple-blue-hover"
              data-testid="landing-create-account"
            >
              Create an account
            </Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="mx-auto max-w-6xl px-5 pb-16 pt-16 text-center md:pt-24">
        <a
          href={REPO}
          className="inline-flex items-center gap-1.5 rounded-full border border-apple-border bg-apple-bg px-3 py-1 text-xs font-medium text-apple-ink hover:border-apple-subtext/40"
          data-testid="open-source-badge"
        >
          <Github className="h-3.5 w-3.5" /> Open source · MIT license
        </a>
        <h1 className="mx-auto mt-6 max-w-3xl text-4xl font-semibold tracking-tight md:text-6xl">
          Your AI growth engine. <span className="text-apple-blue">You approve everything.</span>
        </h1>
        <p className="mx-auto mt-5 max-w-2xl text-base text-apple-subtext md:text-lg">
          Pitchwire finds companies that need what you sell, researches them, drafts the pitch and runs the follow-ups,
          and keeps your blog and socials moving. The AI drafts. You decide what goes out.
        </p>
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <a
            href="#get-started"
            className="inline-flex items-center gap-1.5 rounded-apple-pill bg-apple-blue px-6 py-2.5 text-sm font-medium text-white shadow-apple-button hover:bg-apple-blue-hover"
          >
            Get started <ArrowRight className="h-4 w-4" />
          </a>
          <a
            href={REPO}
            className="inline-flex items-center gap-1.5 rounded-apple-pill border border-apple-border bg-white px-6 py-2.5 text-sm font-medium text-apple-ink hover:bg-apple-bg"
          >
            <Github className="h-4 w-4" /> View on GitHub
          </a>
        </div>
        <div className="mx-auto mt-14 max-w-5xl">
          <Shot src="/landing/leads.png" alt="The Pitchwire lead pipeline with AI-drafted pitches waiting for review" width={1440} height={1060} priority />
          <p className="mt-3 text-xs text-apple-subtext">Fictional demo data.</p>
        </div>
      </section>

      {/* Benefits */}
      <section id="benefits" className="border-t border-apple-border bg-apple-bg py-20">
        <div className="mx-auto max-w-6xl px-5">
          <h2 className="text-center text-3xl font-semibold tracking-tight">Why teams use it</h2>
          <p className="mx-auto mt-3 max-w-2xl text-center text-apple-subtext">
            The busywork of outbound and content, done by AI. The judgment stays with you.
          </p>
          <div className="mt-12 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {BENEFITS.map(({ icon: Icon, title, body }) => (
              <div key={title} className="apple-card p-6" data-testid="benefit">
                <Icon className="h-5 w-5 text-apple-blue" />
                <h3 className="mt-4 text-base font-semibold">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-apple-subtext">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section id="how-it-works" className="py-20">
        <div className="mx-auto max-w-6xl px-5">
          <h2 className="text-center text-3xl font-semibold tracking-tight">How to use Pitchwire</h2>
          <p className="mx-auto mt-3 max-w-2xl text-center text-apple-subtext">
            Five steps from sign-up to replies in your inbox.
          </p>
          <div className="mt-14 space-y-16">
            {STEPS.map((step, i) => (
              <div key={step.title} className="grid items-center gap-8 md:grid-cols-2" data-testid="how-step">
                <div className={i % 2 === 1 ? "md:order-2" : undefined}>
                  <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-apple-blue/10 text-sm font-semibold text-apple-blue">
                    {i + 1}
                  </span>
                  <h3 className="mt-4 text-2xl font-semibold tracking-tight">{step.title}</h3>
                  <p className="mt-3 leading-relaxed text-apple-subtext">{step.body}</p>
                </div>
                <div className={i % 2 === 1 ? "md:order-1" : undefined}>
                  <Shot src={step.image} alt={step.alt} width={step.width} height={step.height} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Who it's for */}
      <section className="border-t border-apple-border bg-apple-bg py-20">
        <div className="mx-auto max-w-6xl px-5">
          <h2 className="text-center text-3xl font-semibold tracking-tight">Built for small teams that sell expertise</h2>
          <div className="mt-10 grid gap-5 md:grid-cols-3">
            {AUDIENCE.map((a) => (
              <div key={a.title} className="apple-card p-6">
                <Users className="h-5 w-5 text-apple-blue" />
                <h3 className="mt-4 font-semibold">{a.title}</h3>
                <p className="mt-2 text-sm text-apple-subtext">{a.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Open source */}
      <section id="open-source" className="py-20">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-5 md:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-apple-green/10 px-3 py-1 text-xs font-medium text-apple-green">
              <BadgeCheck className="h-3.5 w-3.5" /> Free and open source
            </span>
            <h2 className="mt-4 text-3xl font-semibold tracking-tight">Your copy, your brand, your data</h2>
            <ul className="mt-6 space-y-4 text-sm text-apple-subtext">
              <li className="flex gap-3">
                <Scale className="mt-0.5 h-4 w-4 shrink-0 text-apple-ink" />
                <span><strong className="text-apple-ink">MIT licensed.</strong> Use it, change it and run it for your business. No seat fees.</span>
              </li>
              <li className="flex gap-3">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-apple-ink" />
                <span><strong className="text-apple-ink">Self-hosted.</strong> Leads and contacts live in your own database, and go only to the AI providers you allow.</span>
              </li>
              <li className="flex gap-3">
                <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-apple-ink" />
                <span><strong className="text-apple-ink">White-label.</strong> Your name, logo and colour across the dashboard and the pitch decks.</span>
              </li>
              <li className="flex gap-3">
                <Users className="mt-0.5 h-4 w-4 shrink-0 text-apple-ink" />
                <span><strong className="text-apple-ink">Team logins.</strong> The owner invites teammates with a link; nobody else gets in.</span>
              </li>
            </ul>
          </div>
          <Shot src="/landing/brand.png" alt="The dashboard rebranded with a new name, logo and colour" />
        </div>
      </section>

      {/* Get started */}
      <section id="get-started" className="border-t border-apple-border bg-apple-bg py-20">
        <div className="mx-auto max-w-6xl px-5">
          <h2 className="text-center text-3xl font-semibold tracking-tight">Get started</h2>
          <div className="mt-10 grid gap-5 md:grid-cols-3">
            <div className="apple-card flex flex-col p-6" data-testid="start-demo">
              <Laptop className="h-5 w-5 text-apple-blue" />
              <h3 className="mt-4 font-semibold">Try it on your laptop</h3>
              <p className="mt-2 text-sm text-apple-subtext">One command, fictional data, no API keys. Nothing is sent or charged.</p>
              <pre className="mt-4 overflow-x-auto rounded-lg bg-apple-ink px-3 py-2 text-xs text-white">python scripts/demo.py</pre>
              <a href={DOC("LOCAL_DEMO.md")} className="mt-auto pt-4 text-sm font-medium text-apple-blue">Local demo guide →</a>
            </div>
            <div className="apple-card flex flex-col p-6" data-testid="start-deploy">
              <Rocket className="h-5 w-5 text-apple-blue" />
              <h3 className="mt-4 font-semibold">Deploy your own</h3>
              <p className="mt-2 text-sm text-apple-subtext">
                Fork it, then run it on Neon, Fly.io and Vercel. About an hour the first time, with free tiers to start.
              </p>
              <a href={DOC("DEPLOY_YOUR_OWN.md")} className="mt-auto pt-4 text-sm font-medium text-apple-blue">Deploy guide →</a>
            </div>
            <div className="apple-card flex flex-col p-6" data-testid="start-account">
              <Users className="h-5 w-5 text-apple-blue" />
              <h3 className="mt-4 font-semibold">Joining a team?</h3>
              <p className="mt-2 text-sm text-apple-subtext">
                If this workspace is already set up, sign in, or create your account with the invite link the owner sent you.
              </p>
              <div className="mt-auto flex gap-3 pt-4 text-sm font-medium">
                <Link href="/login" className="text-apple-blue">Sign in</Link>
                <Link href="/login?mode=signup" className="text-apple-blue">Create an account</Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-apple-border py-8">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 text-xs text-apple-subtext">
          <p>Pitchwire is open source under the MIT License.</p>
          <div className="flex gap-4">
            <a href={REPO} className="hover:text-apple-ink">GitHub</a>
            <a href={`${REPO}/blob/main/LICENSE`} className="hover:text-apple-ink">License</a>
            <Link href="/privacy" className="hover:text-apple-ink" data-testid="landing-privacy">Privacy</Link>
            <Link href="/terms" className="hover:text-apple-ink" data-testid="landing-terms">Terms</Link>
            <a href="https://www.linkedin.com/in/fortune-macsamuel-b598b6334/" className="hover:text-apple-ink">Built by Fortune Macsamuel</a>
          </div>
        </div>
      </footer>
    </div>
  );
}
