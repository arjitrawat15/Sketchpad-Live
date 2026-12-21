"use client";

import { useState } from "react";

import { ChevronDown, ChevronUp, RefreshCw, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { LiveSummaryState, LiveSummaryStatus } from "@/hooks/use-live-summary";

interface LiveSummaryBarProps {
  liveSummary: LiveSummaryState;
  isPanelOpen: boolean;
  onTogglePanel: () => void;
}

function formatStatusLabel(status: LiveSummaryStatus): string {
  if (status === "basic_only") return "basic only";
  return status;
}

export function LiveSummaryBar({ liveSummary, isPanelOpen, onTogglePanel }: LiveSummaryBarProps) {
  const [isExpanded, setIsExpanded] = useState(false);
  const { summary, status, secondsAgo, hasError, retry } = liveSummary;

  const statusDotClass = hasError
    ? "bg-rose-500"
    : status === "updating"
      ? "animate-pulse bg-blue-500"
      : status === "basic_only"
        ? "bg-amber-500"
        : "bg-emerald-500";

  return (
    <div className="pointer-events-none fixed bottom-16 left-4 right-4 z-20 flex justify-center min-[900px]:bottom-4 min-[900px]:left-1/2 min-[900px]:right-auto min-[900px]:w-[min(760px,calc(100vw-640px))] min-[900px]:-translate-x-1/2">
      <div
        className={`border-canvas-border bg-canvas-toolbar/90 text-canvas-foreground pointer-events-auto flex w-full flex-col overflow-hidden border shadow-xl backdrop-blur-md transition-all duration-200 ease-out ${
          isExpanded ? "max-h-[40vh] rounded-2xl" : "h-11 rounded-full"
        }`}>
        {isExpanded && (
          <div className="border-canvas-border flex min-h-0 flex-1 flex-col border-b">
            <div className="text-canvas-muted-foreground flex items-center justify-between gap-2 px-4 pb-1 pt-2.5 text-[11px]">
              <div className="flex items-center gap-2">
                <span className={`h-2 w-2 rounded-full ${statusDotClass}`} />
                <span className="font-medium capitalize">
                  {hasError ? "offline" : formatStatusLabel(status)}
                </span>
              </div>
              {!hasError && secondsAgo !== null && <span>Updated {secondsAgo}s ago</span>}
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-3 pt-1">
              {hasError ? (
                <div className="flex items-center justify-between gap-3 py-1 text-xs">
                  <span className="text-rose-500 dark:text-rose-400">AI summary offline</span>
                  <Button
                    type="button"
                    size="xs"
                    variant="outline"
                    onClick={retry}
                    className="h-7 gap-1 px-2.5 text-xs">
                    <RefreshCw className="h-3 w-3" />
                    <span>Retry</span>
                  </Button>
                </div>
              ) : (
                <p className="text-canvas-foreground/95 whitespace-pre-wrap text-xs leading-relaxed">
                  {summary || "Reading board..."}
                </p>
              )}
            </div>
          </div>
        )}

        <div
          role="button"
          tabIndex={0}
          onClick={() => setIsExpanded((prev) => !prev)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              setIsExpanded((prev) => !prev);
            }
          }}
          aria-expanded={isExpanded}
          className="flex h-11 shrink-0 cursor-pointer select-none items-center justify-between gap-2.5 px-3">
          <div className="relative flex shrink-0 items-center justify-center rounded-full bg-blue-500/10 p-1.5 text-blue-500">
            <Sparkles className="h-3.5 w-3.5" />
            <span
              className={`ring-canvas-toolbar absolute -right-0.5 -top-0.5 h-2 w-2 rounded-full ring-2 ${statusDotClass}`}
            />
          </div>

          <div className="min-w-0 flex-1">
            {hasError ? (
              <div className="flex items-center gap-2 text-xs">
                <span className="truncate text-rose-500 dark:text-rose-400">AI summary offline</span>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    retry();
                  }}
                  className="border-canvas-border bg-canvas-muted hover:bg-canvas-hover inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium">
                  <RefreshCw className="h-2.5 w-2.5" />
                  Retry
                </button>
              </div>
            ) : (
              <p className="text-canvas-foreground/90 truncate text-xs font-medium">
                {isExpanded ? "Live summary" : summary || "Reading board..."}
              </p>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1">
            <Button
              type="button"
              size="xs"
              variant={isPanelOpen ? "default" : "outline"}
              onClick={(e) => {
                e.stopPropagation();
                onTogglePanel();
              }}
              className="h-7 gap-1 rounded-full px-2.5 text-xs">
              <Sparkles className="h-3 w-3" />
              <span>Ask AI</span>
            </Button>

            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setIsExpanded((prev) => !prev);
              }}
              aria-label={isExpanded ? "Collapse live summary" : "Expand live summary"}
              className="text-canvas-muted-foreground hover:bg-canvas-hover hover:text-canvas-foreground flex h-7 w-7 items-center justify-center rounded-full transition-colors">
              {isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronUp className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
