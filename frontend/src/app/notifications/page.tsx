"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { notificationApi } from "@/lib/api";
import { Card, CardContent } from "@/components/ui/card";
import { ErrorState, LoadingState, RequireRole } from "@/components/shared/states";
import { NotificationList } from "@/components/notifications/notification-list";

function Centre() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["notifications"], queryFn: notificationApi.list });
  const markAll = useMutation({
    mutationFn: () => notificationApi.markRead(null),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900">Notifications</h1>
        <button type="button" disabled={!q.data?.unread || markAll.isPending} onClick={() => markAll.mutate()}
                className="rounded-md border border-gray-300 px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          Mark all read
        </button>
      </div>
      {q.isLoading && <LoadingState label="Loading notifications…" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (
        <Card>
          <CardContent className="p-0">
            <NotificationList items={q.data.items}
                              onOpen={(n) => { if (!n.read) notificationApi.markRead([n.id]).then(() => q.refetch()); }} />
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export default function NotificationsPage() {
  return (
    <RequireRole>
      <Centre />
    </RequireRole>
  );
}
