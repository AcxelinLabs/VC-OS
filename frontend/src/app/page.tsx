"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { isStartupWorkspace } from "@/lib/workspace";
import { LoadingState } from "@/components/shared/states";

const PLATFORM_TENANT = process.env.NEXT_PUBLIC_PLATFORM_TENANT_ID || "vcos-platform";

/** Start page: the platform console for SaaS operators, the founder app for startup workspaces, the dashboard for VC firms. */
export default function Home() {
  const { status, user } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (status === "loading") return;
    router.replace(user?.tenant_id === PLATFORM_TENANT ? "/platform"
      : isStartupWorkspace(user?.tenant_id) ? "/startup" : "/dashboard");
  }, [status, user, router]);
  return <LoadingState label="Opening VC-OS…" />;
}
