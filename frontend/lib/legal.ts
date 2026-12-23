/**
 * Placeholder Privacy Policy and Terms for a hosted Pitchwire (M43).
 *
 * These are a starting template written to match what the software actually does. They are not
 * legal advice: whoever runs a hosted deployment must have them reviewed, set LEGAL_OPERATOR_NAME
 * and LEGAL_CONTACT_EMAIL, and then set LEGAL_REVIEWED=true to remove the template notice.
 * All three are read on the server only.
 */

export interface LegalSection {
  heading: string;
  paragraphs: string[];
}

export interface LegalOperator {
  name: string;
  contact: string;
  reviewed: boolean;
}

export const LEGAL_UPDATED = "December 22, 2026";

export function legalOperator(env: Record<string, string | undefined> = process.env): LegalOperator {
  return {
    name: env.LEGAL_OPERATOR_NAME?.trim() || "the operator of this Pitchwire service",
    contact: env.LEGAL_CONTACT_EMAIL?.trim() || "the contact address the operator publishes",
    reviewed: env.LEGAL_REVIEWED === "true",
  };
}

export function privacySections(op: LegalOperator): LegalSection[] {
  return [
    {
      heading: "Who we are",
      paragraphs: [
        `This service is run by ${op.name} ("we"). It hosts Pitchwire, open-source software for finding sales leads and drafting outreach. This policy covers the hosted service only; if you run Pitchwire yourself, you are responsible for your own deployment.`,
      ],
    },
    {
      heading: "What we collect",
      paragraphs: [
        "Your account: your name, email address and a hashed password, or your Google name, email and profile picture if you sign in with Google. We also keep sign-in sessions, including the IP address and browser they came from.",
        "Your workspace: the company profile, brand, case studies, targeting and scoring settings you enter, and what Pitchwire produces for you: job postings, companies, contacts, drafts, emails, replies, content and logs.",
        "Your connections: the API keys and mailbox details you save in Settings. They are stored encrypted and are never shown back in full.",
      ],
    },
    {
      heading: "How we use it",
      paragraphs: [
        "Only to run the service for you: to sign you in, confirm your email address, run the searches and drafts you set up, send the emails you approve, and keep your workspace separate from everyone else's.",
        "We don't sell your data, use it for advertising, or use your workspace content to train AI models.",
      ],
    },
    {
      heading: "Who else handles it",
      paragraphs: [
        "Services you connect: job boards, contact-lookup tools, AI providers, your mailbox and any publishing or social tools run under your own keys and accounts. Data you send them is covered by their terms, and Pitchwire only sends contact and company data to the providers your compliance settings allow.",
        "Services that run this site: hosting for the dashboard and backend, the database, a provider that sends sign-up confirmation emails, and Google if you choose to sign in with it.",
      ],
    },
    {
      heading: "Contacts in your workspace",
      paragraphs: [
        "Leads and contacts you collect are your data, and you decide how they're used. For that data you are responsible for having a lawful basis and for honouring opt-outs; Pitchwire keeps a suppression list and adds unsubscribe links to help you do so.",
      ],
    },
    {
      heading: "How long we keep it, and deleting it",
      paragraphs: [
        `We keep your account and workspace while your account is open. To delete your workspace and everything in it, or your account, email ${op.contact}. Backups are overwritten within a reasonable period after deletion.`,
      ],
    },
    {
      heading: "Security",
      paragraphs: [
        "Every workspace's data is kept apart from the others in the database, saved keys and passwords are encrypted, and only signed-in members of a workspace can reach it. No system is perfectly secure; tell us at once if you think your account has been misused.",
      ],
    },
    {
      heading: "Your rights",
      paragraphs: [
        `Depending on where you live, you may have the right to see, correct, export or delete your personal information, or to object to how it's used. Email ${op.contact} and we'll respond within 30 days.`,
      ],
    },
    {
      heading: "Changes",
      paragraphs: [
        "If we change this policy in a way that matters, we'll update the date above and tell account owners by email before the change takes effect.",
      ],
    },
  ];
}

export function termsSections(op: LegalOperator): LegalSection[] {
  return [
    {
      heading: "The service",
      paragraphs: [
        `These terms are an agreement between you and ${op.name} for use of this hosted Pitchwire service. By creating an account you accept them. Pitchwire itself is open source under the MIT License: you can always run your own copy instead, under that license.`,
      ],
    },
    {
      heading: "Your account and workspace",
      paragraphs: [
        "You need a confirmed email address. Keep your sign-in details private; you are responsible for what happens in your workspace, including what teammates you invite do there. The workspace owner controls who has access.",
      ],
    },
    {
      heading: "You are the sender",
      paragraphs: [
        "Every email Pitchwire sends goes from your mailbox, in your name, only after a person in your workspace approves it. You are responsible for following the anti-spam and privacy laws that apply to you and your recipients, such as CASL, CAN-SPAM and GDPR. The built-in compliance checks help but are not legal advice and do not guarantee compliance.",
      ],
    },
    {
      heading: "Your keys and costs",
      paragraphs: [
        "You bring your own accounts for AI, job boards, contact lookups and email, and you pay those providers directly under their terms. Spending caps reduce the risk of surprise bills but you remain responsible for your providers' charges.",
      ],
    },
    {
      heading: "AI-generated content",
      paragraphs: [
        "Research, scores, drafts and other content are produced by AI and can be wrong. Review everything before you send or publish it. Nothing is sent or posted without a person approving it.",
      ],
    },
    {
      heading: "Acceptable use",
      paragraphs: [
        "Don't use the service to send spam or deceptive messages, to contact people who have opted out, to break the terms of the services you connect, to harass anyone, to collect data you aren't allowed to, or for anything illegal. Don't try to reach other workspaces or disrupt the service.",
      ],
    },
    {
      heading: "Your content",
      paragraphs: [
        "You own what you put into your workspace and what it produces for you. You give us permission to store and process it only as needed to run the service for you.",
      ],
    },
    {
      heading: "Availability and warranty",
      paragraphs: [
        "The service is provided as is and as available, without warranties of any kind. We may change or stop features, and we'll give account owners reasonable notice before shutting the service down so you can export your data or move to your own copy.",
      ],
    },
    {
      heading: "Limitation of liability",
      paragraphs: [
        "To the extent the law allows, we are not liable for indirect or consequential losses, lost profits or lost data, and our total liability is limited to the amount you paid us for the service in the 12 months before the claim (which may be zero).",
      ],
    },
    {
      heading: "Ending your use",
      paragraphs: [
        `You can stop using the service at any time and ask us to delete your workspace by emailing ${op.contact}. We may suspend or close accounts that break these terms, telling you why where we can.`,
      ],
    },
    {
      heading: "Changes and contact",
      paragraphs: [
        `We'll update the date above when these terms change and tell account owners about important changes before they take effect. Questions: ${op.contact}.`,
      ],
    },
  ];
}
