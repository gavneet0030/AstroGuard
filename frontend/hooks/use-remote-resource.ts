"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export interface RemoteResource<T> {
  data: T | null;
  loading: boolean;
  refreshing: boolean;
  error: string | null;
  updatedAt: string | null;
  refresh: () => Promise<void>;
}

export function useRemoteResource<T>(
  loader: (signal: AbortSignal) => Promise<T>,
  dependencies: readonly unknown[] = [],
  intervalMs = 0
): RemoteResource<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const mounted = useRef(false);
  const hasData = useRef(false);
  const requestSequence = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const sequence = ++requestSequence.current;

    if (!hasData.current) setLoading(true);
    else setRefreshing(true);

    try {
      const result = await loader(controller.signal);
      if (!mounted.current || sequence !== requestSequence.current) return;
      setData(result);
      hasData.current = true;
      setError(null);
      setUpdatedAt(new Date().toISOString());
    } catch (caught) {
      if (!mounted.current || sequence !== requestSequence.current) return;
      if (caught instanceof Error && caught.name === "AbortError") return;
      const message = caught instanceof Error
        ? caught.message
        : "Unable to load backend data.";
      setError(message);
    } finally {
      if (mounted.current && sequence === requestSequence.current) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  // The dependency list is intentionally supplied by the caller.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, dependencies);

  useEffect(() => {
    mounted.current = true;
    void refresh();

    let timer: ReturnType<typeof setInterval> | null = null;
    if (intervalMs > 0) {
      timer = setInterval(() => {
        void refresh();
      }, Math.max(5000, intervalMs));
    }

    return () => {
      mounted.current = false;
      controllerRef.current?.abort();
      if (timer) clearInterval(timer);
    };
  }, [refresh, intervalMs]);

  return {
    data,
    loading,
    refreshing,
    error,
    updatedAt,
    refresh
  };
}