import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { GroundedText, toBlocks } from "./grounded-text";
import { MemoSectionCard } from "./memo-section-card";

const SECTION = {
  content:
    "## Traction\n\n- **ARR:** $4.2M at end of 2025 [1]\n- Churn fell to 3% in 2025 [2][3]\n" +
    "- Grew 121% year over year [unsupported]\n\n| Risk | Severity |\n|---|---|\n| Concentration | High [3] |\n\nWe like the team.",
  citations: [
    { claim: "ARR: $4.2M at end of 2025", source_document: "board-update.pdf", source_chunk_id: "c1", page_number: 1, confidence: 1 },
    { claim: "Churn fell to 3% in 2025", source_document: "customer-review.pdf", source_chunk_id: "c4", page_number: 4, confidence: 1 },
    { claim: "Churn fell to 3% in 2025", source_document: "board-update.pdf", source_chunk_id: "c2", page_number: null, confidence: 1 },
  ],
  unsupported: ["Grew 121% year over year"],
};

describe("GroundedText", () => {
  it("parses headings, lists, tables and paragraphs", () => {
    expect(toBlocks(SECTION.content).map((b) => b.kind)).toEqual(["heading", "list", "table", "paragraph"]);
  });

  it("links citation markers to the section's sources and labels unsupported statements", () => {
    render(<GroundedText text={SECTION.content} sectionKey="traction" citationCount={3} />);
    expect(screen.getByRole("link", { name: "Source 1" })).toHaveAttribute("href", "#cite-traction-1");
    expect(screen.getAllByRole("link", { name: "Source 3" })).toHaveLength(2);   // list + table cell
    const label = screen.getByTestId("unsupported-label");
    expect(label).toHaveTextContent("unsupported");
    expect(label).toHaveAttribute("title", expect.stringMatching(/Not supported by a cited source/));
    expect(screen.getByText("ARR:").tagName).toBe("STRONG");
  });

  it("does not link a marker that has no source", () => {
    render(<GroundedText text="Claim [5]." sectionKey="s" citationCount={1} />);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText("[5]")).toBeInTheDocument();
  });

  it("renders model text as text, never as HTML", () => {
    const { container } = render(
      <GroundedText text={'<img src=x onerror="alert(1)"> <script>alert(1)</script>'} sectionKey="s" citationCount={0} />,
    );
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toContain("<script>alert(1)</script>");
  });
});

describe("MemoSectionCard", () => {
  it("lists sources with anchors and reports unsupported statements", () => {
    const { container } = render(<MemoSectionCard name="traction" section={SECTION} />);
    expect(container.querySelector("#cite-traction-2")).toHaveTextContent("[2] customer-review.pdf");
    expect(container.querySelector("#cite-traction-2")).toHaveTextContent("p.4");
    expect(screen.getByText("1 statement not supported by the sources")).toBeInTheDocument();
  });
});

describe("MemoSectionCard retention marker (F29-NR-16)", () => {
  it("says when a citation's source was deleted under retention", () => {
    const section = { ...SECTION, citations: SECTION.citations.map((c, i) => ({ ...c, source_deleted: i === 0 })) };
    render(<MemoSectionCard name="traction-retention" section={section} />);
    expect(screen.getAllByText("source deleted under the workspace's retention period")).toHaveLength(1);
  });
});
