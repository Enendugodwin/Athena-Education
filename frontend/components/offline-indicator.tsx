"use client";

import { CloudOff, RefreshCw, WifiOff } from "lucide-react";
import * as React from "react";

import { Button, Badge } from "@/components/ui";
import { useOnline } from "@/lib/useResource";
import { pendingCount, syncPendingSubmissions } from "@/lib/offline";
import { useToast } from "@/lib/toast";

export function OfflineIndicator() {
  const online = useOnline();
  const [pending, setPending] = React.useState(0);
  const [syncing, setSyncing] = React.useState(false);
  const toast = useToast();

  const refresh = React.useCallback(async () => {
    try {
      setPending(await pendingCount());
    } catch {
      setPending(0);
    }
  }, []);

  React.useEffect(() => {
    void refresh();
    const interval = window.setInterval(() => void refresh(), 15000);
    return () => window.clearInterval(interval);
  }, [refresh]);

  React.useEffect(() => {
    if (online && pending > 0) {
      void runSync();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [online]);

  async function runSync() {
    if (syncing) return;
    setSyncing(true);
    try {
      const result = await syncPendingSubmissions();
      if (result.synced > 0) {
        toast.success(
          `${result.synced} offline submission${result.synced === 1 ? "" : "s"} synced`,
          "The server confirmed receipt.",
        );
      }
      if (result.failed > 0) {
        toast.error(
          `${result.failed} submission${result.failed === 1 ? "" : "s"} still on this device`,
          "They will retry automatically when you are back online.",
        );
      }
      await refresh();
    } finally {
      setSyncing(false);
    }
  }

  return (
    <div className="flex items-center gap-2">
      {!online ? (
        <Badge tone="warning">
          <WifiOff className="h-3.5 w-3.5" aria-hidden />
          Offline
        </Badge>
      ) : null}
      {pending > 0 ? (
        <Button
          variant="secondary"
          size="sm"
          onClick={() => void runSync()}
          loading={syncing}
          aria-label={`${pending} submissions waiting to sync`}
        >
          <CloudOff className="h-3.5 w-3.5" aria-hidden />
          <span className="hidden sm:inline">{pending} to sync</span>
          {online ? <RefreshCw className="h-3.5 w-3.5" aria-hidden /> : null}
        </Button>
      ) : null}
    </div>
  );
}
