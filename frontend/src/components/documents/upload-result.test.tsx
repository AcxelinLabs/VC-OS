import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { UploadResult } from "./upload-panel";

const base = { job_id: "j", document_id: "d", message: "msg", content_flags: [] as string[] };

describe("UploadResult", () => {
  it("shows each ingestion outcome (F02-T05 quarantine, F02-T06 hidden text)", () => {
    const { rerender } = render(<UploadResult result={{ ...base, status: "completed" }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Stored and indexed");

    rerender(<UploadResult result={{ ...base, status: "completed", content_flags: ["hidden_text:no_contrast", "hidden_injection:score_directive"] }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Stored — hidden text found");
    expect(screen.getByText(/no visible contrast/)).toBeInTheDocument();
    expect(screen.getByText("In hidden text: Tries to dictate a score")).toBeInTheDocument();

    rerender(<UploadResult result={{ ...base, status: "quarantined" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Quarantined — sensitive data found");
    expect(screen.getByRole("link", { name: "approval queue" })).toHaveAttribute("href", "/approvals");

    rerender(<UploadResult result={{ ...base, status: "failed", message: "secret internals" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("could not be processed");
    expect(screen.queryByText("secret internals")).toBeNull();
  });

  it("explains a virus-scan refusal (owner decision 2026-11-23: every upload is scanned)", () => {
    const { rerender } = render(<UploadResult result={{ ...base, document_id: null, status: "rejected_malware", message: "x" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Refused — malware found");
    expect(screen.getByRole("alert")).toHaveTextContent("It was deleted; nothing was stored or analysed.");
    expect(screen.queryByText("Stored and indexed")).toBeNull();

    rerender(<UploadResult result={{ ...base, document_id: null, status: "scan_unavailable",
                                     message: "Virus scanning is unavailable right now, so the file was not accepted; nothing was stored. Try again in a few minutes." }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Not accepted — virus scan unavailable");
    expect(screen.getByRole("alert")).toHaveTextContent("Try again in a few minutes.");
  });
});
