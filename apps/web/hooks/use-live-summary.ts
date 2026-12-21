"use client";

import { useCallback, useEffect, useState } from "react";

import api from "@/lib/apt";

export type LiveSummaryStatus = "updating" | "ready" | "basic_only";

interface LiveSummaryApiResponse {
  summary: string;
  status: LiveSummaryStatus;
  updatedAt: string;
}

export interface LiveSummaryState {
  summary: string;
  status: LiveSummaryStatus;
  updatedAt: string | null;
  secondsAgo: number | null;
  hasError: boolean;
  retry: () => void;
}

const POLL_INTERVAL_MS = 8_000;

export function useLiveSummary(roomId: string): LiveSummaryState {
  const [summary, setSummary] = useState<string>("");
  const [status, setStatus] = useState<LiveSummaryStatus>("updating");
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const [secondsAgo, setSecondsAgo] = useState<number | null>(null);
  const [hasError, setHasError] = useState(false);
  const [retryToken, setRetryToken] = useState(0);

  const fetchSummary = useCallback(async (): Promise<boolean> => {
    try {
      const response = await api.get<LiveSummaryApiResponse>("/ai/live-summary", {
        params: { roomId },
      });
      const nextSummary = response.data.summary ?? "";
      const nextStatus = response.data.status ?? "ready";
      const nextUpdatedAt = response.data.updatedAt ?? new Date().toISOString();

      setSummary((prev) => (prev === nextSummary ? prev : nextSummary));
      setStatus((prev) => (prev === nextStatus ? prev : nextStatus));
      setUpdatedAt(nextUpdatedAt);
      setHasError(false);
      return true;
    } catch {
      setHasError(true);
      return false;
    }
  }, [roomId]);

  useEffect(() => {
    if (hasError) {
      return;
    }

    let cancelled = false;
    let intervalId: ReturnType<typeof setInterval> | null = null;

    const runPoll = async () => {
      if (cancelled || document.hidden) return;
      const ok = await fetchSummary();
      if (!ok && intervalId) {
        clearInterval(intervalId);
        intervalId = null;
      }
    };

    const startPolling = () => {
      if (intervalId) return;
      intervalId = setInterval(() => {
        void runPoll();
      }, POLL_INTERVAL_MS);
    };

    const stopPolling = () => {
      if (intervalId) {
        clearInterval(intervalId);
        intervalId = null;
      }
    };

    const handleVisibilityChange = () => {
      if (document.hidden) {
        stopPolling();
      } else {
        void runPoll();
        startPolling();
      }
    };

    if (!document.hidden) {
      void runPoll();
      startPolling();
    }

    document.addEventListener("visibilitychange", handleVisibilityChange);

    return () => {
      cancelled = true;
      stopPolling();
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [fetchSummary, hasError, retryToken]);

  useEffect(() => {
    if (!updatedAt) {
      setSecondsAgo(null);
      return;
    }

    const computeSeconds = () => {
      const timestamp = Date.parse(updatedAt);
      if (Number.isNaN(timestamp)) {
        setSecondsAgo(0);
        return;
      }
      setSecondsAgo(Math.max(0, Math.floor((Date.now() - timestamp) / 1000)));
    };

    computeSeconds();
    const timerId = setInterval(computeSeconds, 1000);
    return () => clearInterval(timerId);
  }, [updatedAt]);

  const retry = useCallback(() => {
    setHasError(false);
    setRetryToken((prev) => prev + 1);
  }, []);

  return {
    summary,
    status,
    updatedAt,
    secondsAgo,
    hasError,
    retry,
  };
}
