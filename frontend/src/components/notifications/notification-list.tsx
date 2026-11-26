"use client";

import Link from "next/link";
import type { AppNotification } from "@/types";

export function timeAgo(iso: string, now: Date = new Date()): string {
  const seconds = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 1000));
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`;
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

/** A list of in-app notifications (F29-NR-08). Titles come from fixed server templates. */
export function NotificationList({ items, onOpen }: { items: AppNotification[]; onOpen?: (n: AppNotification) => void }) {
  if (items.length === 0) return <p className="px-4 py-6 text-center text-sm text-gray-500">No notifications.</p>;
  return (
    <ul className="divide-y divide-gray-100" aria-label="Notifications">
      {items.map((n) => (
        <li key={n.id} className={n.read ? "bg-white" : "bg-brand-50"}>
          <Link href={n.link || "#"} onClick={() => onOpen?.(n)} className="flex items-start gap-3 px-4 py-3 hover:bg-gray-50">
            <span aria-hidden className={`mt-1.5 h-2 w-2 flex-shrink-0 rounded-full ${n.read ? "bg-transparent" : "bg-brand-600"}`} />
            <span className="flex-1">
              <span className={`block text-sm ${n.read ? "text-gray-700" : "font-medium text-gray-900"}`}>
                {n.title}
                {!n.read && <span className="sr-only"> (unread)</span>}
              </span>
              <span className="block text-xs text-gray-500">{timeAgo(n.created_at)}</span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
