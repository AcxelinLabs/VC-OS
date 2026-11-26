"use client";

import { useQuery } from "@tanstack/react-query";
import { founderApi } from "@/lib/api";
import { RequireRole, ErrorState } from "@/components/shared/states";
import { useAuth } from "@/lib/auth";
import { isStartupWorkspace } from "@/lib/workspace";
import { UploadPanel } from "@/components/documents/upload-panel";
import { DocumentList } from "@/components/documents/document-list";
import { ConsentRenewal } from "@/components/startup/founder";

/** Founder documents: upload (PDF/PPTX/DOCX/XLSX ≤ 25 MB) and versions (F04-NR-09, F30-T14). */
export default function StartupDocumentsPage() {
  const { user } = useAuth();
  const ws = useQuery({ queryKey: ["startup-workspace"], queryFn: founderApi.workspace,
                        enabled: isStartupWorkspace(user?.tenant_id) });
  return (
    <RequireRole>
      {!isStartupWorkspace(user?.tenant_id) ? <ErrorState message="This page is for startup workspaces." /> : (
        <div className="mx-auto max-w-4xl space-y-6">
          <h1 className="text-2xl font-bold text-gray-900">Documents</h1>
          {ws.data && !ws.data.consent_current && <ConsentRenewal />}
          <UploadPanel founder />
          <DocumentList />
        </div>
      )}
    </RequireRole>
  );
}
