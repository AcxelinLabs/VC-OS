"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { describeError, notificationApi } from "@/lib/api";
import { NotificationList } from "./notification-list";

/** Header bell: unread count (refreshed every minute) and the latest notifications. */
export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["notifications"], queryFn: notificationApi.list, refetchInterval: 60_000 });
  const markAll = useMutation({
    mutationFn: () => notificationApi.markRead(null),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const markOne = useMutation({
    mutationFn: (id: string) => notificationApi.markRead([id]),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open]);

  const unread = q.data?.unread ?? 0;
  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="relative rounded-md p-1.5 text-gray-500 hover:bg-gray-100 hover:text-gray-800"
      >
        <svg width={20} height={20} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
        {unread > 0 && (
          <span data-testid="unread-badge" className="absolute -right-0.5 -top-0.5 min-w-[18px] rounded-full bg-red-600 px-1 text-center text-[11px] font-semibold leading-[18px] text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div role="dialog" aria-label="Notifications" className="absolute right-0 z-20 mt-2 w-80 overflow-hidden rounded-lg border border-gray-200 bg-white shadow-lg">
          <div className="flex items-center justify-between border-b border-gray-100 px-4 py-2">
            <span className="text-sm font-semibold text-gray-900">Notifications</span>
            <button type="button" disabled={!unread || markAll.isPending} onClick={() => markAll.mutate()}
                    className="text-xs text-brand-600 hover:underline disabled:text-gray-400 disabled:no-underline">
              Mark all read
            </button>
          </div>
          <div className="max-h-96 overflow-y-auto">
            {q.isLoading && <p role="status" className="px-4 py-6 text-sm text-gray-500">Loading…</p>}
            {q.isError && <p role="alert" className="px-4 py-6 text-sm text-red-700">{describeError(q.error)}</p>}
            {q.data && (
              <NotificationList items={q.data.items.slice(0, 8)}
                                onOpen={(n) => { if (!n.read) markOne.mutate(n.id); setOpen(false); }} />
            )}
          </div>
          <Link href="/notifications" onClick={() => setOpen(false)}
                className="block border-t border-gray-100 px-4 py-2 text-center text-sm text-brand-600 hover:bg-gray-50">
            See all
          </Link>
        </div>
      )}
    </div>
  );
}
