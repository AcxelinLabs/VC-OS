import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/lib/auth", () => ({ getAccessToken: vi.fn(async () => "token-1") }));

import { DocumentList } from "./document-list";

const doc = (over = {}) => ({
  id: "d2", file_name: "deck.pdf", file_type: "pdf", doc_type: "pitch_deck", status: "parsed", version_number: 2,
  version_root_id: "d1", previous_version_id: "d1", has_newer_version: false, created_at: "2026-11-23T10:00:00Z", ...over,
});

function renderList() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><DocumentList /></QueryClientProvider>);
}

afterEach(() => vi.unstubAllGlobals());

describe("documents and versions (F30-T14)", () => {
  it("explains add-only documents in a startup workspace and shows the version history", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/versions"))
        return new Response(JSON.stringify([doc(), doc({ id: "d1", version_number: 1, previous_version_id: null, has_newer_version: true })]));
      return new Response(JSON.stringify({ items: [doc()], total: 1, page: 1, page_size: 20, add_only: true }));
    }));
    renderList();
    expect(await screen.findByText(/cannot be changed or deleted\. To update one, upload a new version/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /delete/i })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "All 2 versions" }));
    const history = await screen.findByRole("list", { name: "Versions of deck.pdf" });
    expect(within(history).getByText("Version 1").parentElement).toHaveTextContent("kept · not used for search");
    expect(within(history).getByText("Version 2").parentElement).toHaveTextContent("current");
  });

  it("uploads a new version with the replaced document's id", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      if (url.includes("/v1/documents")) return new Response(JSON.stringify({ items: [doc()], total: 1, page: 1, page_size: 20, add_only: false }));
      if (url.includes("/presign")) return new Response(JSON.stringify({ upload_url: "http://store/put", s3_key: "tenants/t/raw/k/deck.pdf" }));
      if (url === "http://store/put") return new Response("", { status: 200 });
      return new Response(JSON.stringify({ job_id: "j", document_id: "d3", status: "completed", content_flags: [], version_number: 3,
                                           message: "Version 3 was stored and indexed; earlier versions are kept." }));
    }));
    renderList();
    await userEvent.click(await screen.findByRole("button", { name: "Upload new version" }));
    expect(screen.getByRole("heading", { name: "Upload a new version of deck.pdf" })).toBeInTheDocument();
    expect(screen.getByText(/This becomes version 3\. Version 2 and earlier are kept unchanged/)).toBeInTheDocument();
    await userEvent.upload(screen.getByLabelText("New version file"), new File(["v3"], "deck.pdf", { type: "application/pdf" }));
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/v1/upload/confirm"))).toBe(true));
    const confirm = calls.find((c) => c.url.endsWith("/v1/upload/confirm"))!;
    expect(JSON.parse(confirm.init!.body as string).replaces_document_id).toBe("d2");
  });

  it("offers no new version for a fund policy (versioned on the policy page)", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({
      items: [doc({ doc_type: "fund_policy", version_number: 1 })], total: 1, page: 1, page_size: 20, add_only: false }))));
    renderList();
    await screen.findByText("deck.pdf");
    expect(screen.queryByRole("button", { name: "Upload new version" })).toBeNull();
  });

  it("shows an error state when the list cannot be loaded", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 503 })));
    renderList();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});
