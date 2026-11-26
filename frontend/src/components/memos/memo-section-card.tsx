import type { MemoSection } from "@/types";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { GroundedText } from "@/components/memos/grounded-text";

export function MemoSectionCard({ name, section }: { name: string; section: MemoSection }) {
  return (
    <Card>
      <CardHeader>
        <h2 className="text-lg font-semibold capitalize text-gray-900">{name.replace(/_/g, " ")}</h2>
      </CardHeader>
      <CardContent className="space-y-4">
        <GroundedText text={section.content} sectionKey={name} citationCount={section.citations.length} />
        {section.unsupported.length > 0 && (
          <div className="rounded-md border border-amber-200 bg-amber-50 p-3">
            <p className="text-xs font-medium text-amber-900">
              {section.unsupported.length} statement{section.unsupported.length > 1 ? "s" : ""} not supported by the sources
            </p>
            <p className="mt-0.5 text-xs text-amber-800">They are marked “unsupported” above — verify them before relying on them.</p>
          </div>
        )}
        {section.citations.length > 0 && (
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-gray-500">Sources</p>
            <ol className="mt-1 space-y-1 text-xs text-gray-600">
              {section.citations.map((c, i) => (
                <li key={i} id={`cite-${name}-${i + 1}`} className="scroll-mt-20">
                  <span className="font-medium text-gray-800">[{i + 1}] {c.source_document}</span>
                  {c.page_number != null && <span className="text-gray-500"> · p.{c.page_number}</span>}
                  {c.source_deleted && (
                    <span className="ml-1 rounded bg-gray-100 px-1.5 py-0.5 text-[11px] text-gray-600">
                      source deleted under the workspace's retention period
                    </span>
                  )}
                  <span className="block text-gray-500">for: “{c.claim.length > 140 ? `${c.claim.slice(0, 140)}…` : c.claim}”</span>
                </li>
              ))}
            </ol>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
