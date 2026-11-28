"use client";

import * as React from "react";

export interface AsyncState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
}

/** Small data hook: one place that owns loading, error and refetch behaviour. */
export function useResource<T>(
  loader: () => Promise<T>,
  deps: React.DependencyList = [],
  options: { enabled?: boolean } = {},
): AsyncState<T> {
  const { enabled = true } = options;
  const [data, setData] = React.useState<T | null>(null);
  const [loading, setLoading] = React.useState(enabled);
  const [error, setError] = React.useState<string | null>(null);
  const [nonce, setNonce] = React.useState(0);

  const loaderRef = React.useRef(loader);
  loaderRef.current = loader;

  React.useEffect(() => {
    if (!enabled) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    loaderRef
      .current()
      .then((value) => {
        if (active) setData(value);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Request failed");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nonce, enabled, ...deps]);

  const reload = React.useCallback(() => setNonce((value) => value + 1), []);

  return { data, loading, error, reload };
}

export function useOnline() {
  const [online, setOnline] = React.useState(true);

  React.useEffect(() => {
    setOnline(navigator.onLine);
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => {
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
  }, []);

  return online;
}

/** Poll a job until it finishes. Used for every asynchronous AI operation. */
export function useJobPolling(
  jobId: string | null,
  onDone: (status: string) => void,
  intervalMs = 1500,
) {
  React.useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    let timer: number | undefined;
    let attempts = 0;

    const tick = async () => {
      attempts += 1;
      try {
        const { api } = await import("@/lib/api");
        const job = await api<{ status: string }>(`/ai/jobs/${jobId}`);
        if (cancelled) return;
        if (job.status === "succeeded" || job.status === "failed" || job.status === "cancelled") {
          onDone(job.status);
          return;
        }
      } catch {
        // Transient failure: keep polling a few more times.
      }
      if (attempts > 200) {
        onDone("failed");
        return;
      }
      timer = window.setTimeout(tick, intervalMs);
    };

    timer = window.setTimeout(tick, 600);
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, intervalMs]);
}
