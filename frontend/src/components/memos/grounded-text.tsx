import { Fragment, type ReactNode } from "react";

/**
 * Renders a grounded memo section (F02-T09) without HTML injection: the text is Markdown-like
 * (headings, bullets, **bold**, tables) written by a model from untrusted documents, so it is
 * turned into React elements — never into raw HTML.
 *   [1] / [1][2]   → links to the section's sources (#cite-<section>-<n>)
 *   [unsupported]  → a visible label: the statement is not backed by a cited source
 */

const MARKERS = /(\[unsupported\]|\[\d+\])/g;

export function renderInline(text: string, sectionKey: string, citationCount: number): ReactNode[] {
  const out: ReactNode[] = [];
  text.split(MARKERS).forEach((part, i) => {
    if (!part) return;
    if (part === "[unsupported]") {
      out.push(
        <span
          key={i}
          className="ml-1 rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-900"
          title="Not supported by a cited source — verify before relying on it"
          data-testid="unsupported-label"
        >
          unsupported
        </span>,
      );
      return;
    }
    const marker = part.match(/^\[(\d+)\]$/);
    if (marker) {
      const n = Number(marker[1]);
      out.push(
        n >= 1 && n <= citationCount ? (
          <sup key={i}>
            <a href={`#cite-${sectionKey}-${n}`} className="text-brand-700 hover:underline" aria-label={`Source ${n}`}>
              {`[${n}]`}
            </a>
          </sup>
        ) : (
          <sup key={i}>{`[${n}]`}</sup>
        ),
      );
      return;
    }
    // **bold**
    part.split(/(\*\*[^*]+\*\*)/g).forEach((piece, j) => {
      if (!piece) return;
      out.push(
        piece.startsWith("**") && piece.endsWith("**") && piece.length > 4
          ? <strong key={`${i}-${j}`}>{piece.slice(2, -2)}</strong>
          : <Fragment key={`${i}-${j}`}>{piece}</Fragment>,
      );
    });
  });
  return out;
}

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "list"; items: string[] }
  | { kind: "table"; rows: string[][] }
  | { kind: "paragraph"; text: string }
  | { kind: "rule" };

export function toBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();
    if (!trimmed) continue;
    const heading = trimmed.match(/^(#{1,6})\s+(.*)$/);
    if (heading) {
      blocks.push({ kind: "heading", level: heading[1].length, text: heading[2] });
      continue;
    }
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      blocks.push({ kind: "rule" });
      continue;
    }
    if (trimmed.startsWith("|")) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        const row = lines[i].trim();
        if (!/^\|?[\s|:-]+\|?$/.test(row)) rows.push(row.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
        i++;
      }
      i--;
      blocks.push({ kind: "table", rows });
      continue;
    }
    const bullet = trimmed.match(/^(?:[-*+•]|\d+[.)])\s+(.*)$/);
    if (bullet) {
      const last = blocks[blocks.length - 1];
      if (last && last.kind === "list") last.items.push(bullet[1]);
      else blocks.push({ kind: "list", items: [bullet[1]] });
      continue;
    }
    blocks.push({ kind: "paragraph", text: trimmed });
  }
  return blocks;
}

export function GroundedText({ text, sectionKey, citationCount }: { text: string; sectionKey: string; citationCount: number }) {
  return (
    <div className="space-y-3 text-sm leading-relaxed text-gray-700">
      {toBlocks(text).map((block, i) => {
        if (block.kind === "heading")
          return (
            <p key={i} className={block.level <= 2 ? "text-base font-semibold text-gray-900" : "font-semibold text-gray-900"}>
              {renderInline(block.text, sectionKey, citationCount)}
            </p>
          );
        if (block.kind === "rule") return <hr key={i} className="border-gray-200" />;
        if (block.kind === "list")
          return (
            <ul key={i} className="list-disc space-y-1 pl-5">
              {block.items.map((item, j) => <li key={j}>{renderInline(item, sectionKey, citationCount)}</li>)}
            </ul>
          );
        if (block.kind === "table")
          return (
            <table key={i} className="w-full border-collapse text-xs">
              <tbody>
                {block.rows.map((row, r) => (
                  <tr key={r} className={r === 0 ? "bg-gray-50 font-medium" : "border-t border-gray-100"}>
                    {row.map((cell, c) => <td key={c} className="px-2 py-1">{renderInline(cell, sectionKey, citationCount)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          );
        return <p key={i}>{renderInline(block.text, sectionKey, citationCount)}</p>;
      })}
    </div>
  );
}
