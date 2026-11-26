/**
 * Founder-facing documents accepted at onboarding (F04-NR-07). Versions must equal
 * shared/tenancy/consent.py (the server rejects any other version).
 *
 * STATUS: terms of use APPROVED by the owner on 2026-11-23 (text unchanged, version 2026-11-23).
 * Data notice version 2026-11-23.2: adds the virus scan of every upload (owner decision 2026-11-23);
 * founders who accepted 2026-11-23 are asked to accept the new version before their next upload.
 * Any change to either text needs a new version and the owner's approval.
 */

export const LEGAL_NOTICE = "The versions you accept are recorded with the date.";

export const DATA_NOTICE = {
  version: "2026-11-23.2",
  title: "How VC-OS handles your startup's data",
  sections: [
    {
      heading: "What is stored",
      body: "Your account (e-mail address, name), your workspace name, the files you upload (the original file, its extracted text and a search index) and the analyses VC-OS produces from them. Every change to a document is stored as a new version; earlier versions are kept.",
    },
    {
      heading: "Who can see it",
      body: "Only the members of your startup workspace. VC-OS never shares, sends or feeds your documents, data or results to any VC firm or any other workspace, and its AI agents never pass data between workspaces. If you want an investor to see something, you send it yourself, for example by e-mail.",
    },
    {
      heading: "AI processing",
      body: "Analyses run through VC-OS's model gateway. Content that contains personal data is processed only by models that VC-OS hosts itself. Other content may be processed by an external AI provider, unless your workspace settings select self-hosted models only. Usage is recorded as counts and cost, without the content of prompts or responses.",
    },
    {
      heading: "Checks on upload",
      body: "Every uploaded file is first scanned for viruses and other malware by a scanner that VC-OS runs itself (the file is not sent to any outside service); an infected file is deleted and nothing from it is stored. Files are then checked for sensitive personal or financial data (such files are quarantined and not analysed), hidden text and instructions aimed at the AI.",
    },
    {
      heading: "Deletion",
      body: "Documents used in your workspace are not deleted one by one: a change is a new version. A workspace admin can delete the whole workspace in Workspace settings; this erases its documents, analyses and user accounts, and you receive a confirmation e-mail.",
    },
  ],
};

export const TERMS = {
  version: "2026-11-23",
  title: "Terms of use",
  sections: [
    {
      heading: "The service",
      body: "VC-OS gives your startup a private workspace to upload pitch materials and receive AI-generated feedback. AI output is advisory: it can be incomplete or wrong, and investment decisions are made by people.",
    },
    {
      heading: "Your content",
      body: "You upload only material you are allowed to share. You remain responsible for what you send to investors outside VC-OS.",
    },
    {
      heading: "Acceptable use",
      body: "Do not upload malware, other people's personal data you have no right to process, or content meant to manipulate the AI. Accounts may be rate-limited or suspended to protect the service.",
    },
  ],
};
