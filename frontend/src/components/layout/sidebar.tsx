"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { useAuth } from "@/lib/auth";
import { isStartupWorkspace } from "@/lib/workspace";

const PLATFORM_TENANT = process.env.NEXT_PUBLIC_PLATFORM_TENANT_ID || "vcos-platform";

// audience: "tenant" = VC-firm workspaces, "startup" = founder workspaces (F04; pages under /startup,
// signed in with the founder client), "platform" = SaaS operator (platform tenant), "all"
type NavItem = { href: string; label: string; icon: string; roles?: string[];
                 audience: "tenant" | "startup" | "platform" | "all" };

const NAV_ITEMS: NavItem[] = [
  { href: "/startup", label: "Home", icon: "LayoutDashboard", audience: "startup" },
  { href: "/startup/documents", label: "Documents", icon: "Upload", audience: "startup" },
  { href: "/startup/feedback", label: "Feedback", icon: "FileText", audience: "startup" },
  { href: "/startup/plan", label: "Plan", icon: "Coins", audience: "startup" },
  { href: "/startup/team", label: "Team", icon: "Users", roles: ["admin"], audience: "startup" },
  { href: "/startup/settings", label: "Workspace settings", icon: "Sliders", roles: ["admin"], audience: "startup" },
  { href: "/platform", label: "Platform", icon: "Building", roles: ["platform_admin", "platform_viewer"], audience: "platform" },
  { href: "/dashboard", label: "Dashboard", icon: "LayoutDashboard", audience: "tenant" },
  { href: "/startups", label: "Pipeline", icon: "Rocket", audience: "tenant" },
  { href: "/documents", label: "Documents", icon: "Upload", audience: "tenant" },
  { href: "/memos", label: "Memos", icon: "FileText", audience: "tenant" },
  { href: "/approvals", label: "Approvals", icon: "CheckCircle", audience: "tenant" },
  { href: "/workflows", label: "Workflows", icon: "Workflow", audience: "tenant" },
  { href: "/portfolio", label: "Portfolio", icon: "BarChart3", audience: "tenant" },
  { href: "/usage", label: "Usage & cost", icon: "Coins", roles: ["admin"], audience: "tenant" },
  { href: "/admin/users", label: "Users", icon: "Users", roles: ["admin"], audience: "tenant" },
  { href: "/admin/settings", label: "Workspace settings", icon: "Sliders", roles: ["admin"], audience: "tenant" },
  { href: "/notifications", label: "Notifications", icon: "Bell", audience: "all" },
  { href: "/settings", label: "Settings", icon: "Settings", audience: "tenant" },
];

/** Items the signed-in user may use (the services enforce the same rules independently). */
export function visibleNav(user: { tenant_id: string } | null, hasRole: (...r: string[]) => boolean,
                           platformTenant: string = PLATFORM_TENANT): NavItem[] {
  if (!user) return [];
  const audience = user.tenant_id === platformTenant ? "platform"
    : isStartupWorkspace(user.tenant_id) ? "startup"
    : user.tenant_id ? "tenant" : "none";                        // a founder before onboarding: no workspace yet
  return NAV_ITEMS.filter((item) =>
    (item.audience === audience || (item.audience === "all" && audience !== "none" && audience !== "startup"))
    && (!item.roles || hasRole(...item.roles)));
}

function NavIcon({ name }: { name: string }) {
  // Simple SVG icons to avoid importing full icon library at build
  const icons: Record<string, string> = {
    LayoutDashboard: "M3 3h7v7H3V3Zm11 0h7v7h-7V3ZM3 14h7v7H3v-7Zm11 0h7v7h-7v-7Z",
    Rocket: "M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09ZM12 15l-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2Z",
    FileText: "M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2ZM8 13h8M8 17h8M10 9h4",
    CheckCircle: "M22 11.08V12a10 10 0 1 1-5.93-9.14M22 4 12 14.01l-3-3",
    BarChart3: "M18 20V10M12 20V4M6 20v-6",
    Coins: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20ZM15 9.5c0-1.4-1.3-2.5-3-2.5s-3 1-3 2.4c0 3.1 6 1.6 6 4.7 0 1.4-1.3 2.4-3 2.4s-3-1.1-3-2.5M12 5.5V7M12 17v1.5",
    Building: "M3 21h18M5 21V7l7-4 7 4v14M9 9h1M9 13h1M9 17h1M14 9h1M14 13h1M14 17h1",
    Users: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75",
    Sliders: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6",
    Bell: "M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0",
    Upload: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12",
    Workflow: "M3 3h6v6H3zM15 15h6v6h-6zM9 6h6a3 3 0 0 1 3 3v6",
    Settings: "M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z",
  };
  return (
    <svg xmlns="http://www.w3.org/2000/svg" width={20} height={20} viewBox="0 0 24 24"
      fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      <path d={icons[name] || icons.LayoutDashboard} />
    </svg>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const { user, hasRole } = useAuth();

  return (
    <aside className="hidden w-56 flex-shrink-0 border-r border-gray-200 bg-white md:flex md:flex-col">
      <div className="flex h-14 items-center gap-2 border-b border-gray-200 px-4">
        <div className="h-7 w-7 rounded-md bg-brand-600 flex items-center justify-center text-white text-xs font-bold">
          VC
        </div>
        <span className="text-sm font-semibold text-gray-900">VC-OS</span>
      </div>
      <nav className="flex-1 space-y-0.5 px-2 py-3">
        {visibleNav(user, hasRole).map((item) => {
          const active = item.href === "/startup" ? pathname === "/startup" : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                active
                  ? "bg-brand-50 text-brand-700"
                  : "text-gray-600 hover:bg-gray-100 hover:text-gray-900"
              )}
            >
              <NavIcon name={item.icon} />
              {item.label}
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}
