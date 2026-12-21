"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useRef, useState } from "react";

import axios from "axios";
import {
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Loader2,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  X,
} from "lucide-react";

import api from "@/lib/apt";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import type { LiveSummaryState, LiveSummaryStatus } from "@/hooks/use-live-summary";

interface AskSource {
  n: number;
  sourceType: string;
  sourceId: string;
  snippet: string;
  similarity: number;
}

interface AskApiResponse {
  answer: string;
  sources: AskSource[];
  interactionId?: string | null;
}

interface RoomSearchHit {
  sourceType: string;
  sourceId: string;
  snippet: string;
  similarity: number;
}

interface RoomSearchResult {
  roomId: string;
  roomSlug: string;
  bestSimilarity: number;
  hits: RoomSearchHit[];
}

interface SearchApiResponse {
  success: boolean;
  results: RoomSearchResult[];
  totalRooms: number;
  indexedRoomCount: number;
}

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: AskSource[];
  isError?: boolean;
}

interface AiPanelProps {
  roomId: string;
  isOpen: boolean;
  onClose: () => void;
  liveSummary: LiveSummaryState;
}

const SUGGESTION_CHIPS = [
  "What is drawn on the board?",
  "Summarize this room",
  "What did we discuss in chat?",
] as const;

function formatSourceType(sourceType: string): string {
  if (sourceType === "board") return "board drawing";
  if (sourceType === "live summary") return "live summary";
  if (sourceType === "shape_text") return "text shape";
  if (sourceType === "chat") return "chat";
  return sourceType;
}

function formatSummaryStatus(status: LiveSummaryStatus): string {
  if (status === "basic_only") return "basic only";
  return status;
}

function formatAiErrorMessage(error: unknown, fallback = "Request failed. Please try again."): string {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    if (status === 503) return "AI is offline";
    if (status === 504) return "Taking too long, try again";
    if (status === 403) return "You don't have permission to access this room";
    if (status === 404) return "Room not found";
    const data = error.response?.data as { error?: string; detail?: string } | undefined;
    if (data?.error) return data.error;
    if (data?.detail) return data.detail;
  }
  return fallback;
}

export function AiPanel({ roomId, isOpen, onClose, liveSummary }: AiPanelProps) {
  const router = useRouter();
  const [activeTab, setActiveTab] = useState<string>("ask");
  const [isSummaryExpanded, setIsSummaryExpanded] = useState(true);
  const [isPreparing, setIsPreparing] = useState(false);
  const [hasPrepared, setHasPrepared] = useState(false);

  const [question, setQuestion] = useState("");
  const [isAsking, setIsAsking] = useState(false);
  const [turns, setTurns] = useState<ChatTurn[]>([]);

  const [searchQuery, setSearchQuery] = useState("");
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [hasSearched, setHasSearched] = useState(false);
  const [searchResults, setSearchResults] = useState<RoomSearchResult[]>([]);
  const [indexedRoomCount, setIndexedRoomCount] = useState<number | null>(null);
  const [totalRooms, setTotalRooms] = useState<number>(0);

  const indexPromiseRef = useRef<Promise<void> | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isOpen || hasPrepared || indexPromiseRef.current) {
      return;
    }

    setIsPreparing(true);
    indexPromiseRef.current = api
      .post("/ai/index-room", { roomId })
      .then(() => undefined)
      .catch(() => undefined)
      .finally(() => {
        setIsPreparing(false);
        setHasPrepared(true);
      });
  }, [hasPrepared, isOpen, roomId]);

  useEffect(() => {
    if (isOpen && activeTab === "ask") {
      endRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [isOpen, activeTab, turns, isAsking]);

  async function submitQuestion(rawQuestion: string) {
    const trimmed = rawQuestion.trim();
    if (!trimmed || isAsking) return;

    if (indexPromiseRef.current && !hasPrepared) {
      await indexPromiseRef.current;
    }

    const userTurn: ChatTurn = {
      id: `u_${Date.now()}`,
      role: "user",
      content: trimmed,
    };

    setTurns((prev) => [...prev, userTurn]);
    setQuestion("");
    setIsAsking(true);

    try {
      const response = await api.post<AskApiResponse>(
        "/ai/ask",
        { roomId, question: trimmed },
        { timeout: 125_000 }
      );
      const assistantTurn: ChatTurn = {
        id: `a_${Date.now()}`,
        role: "assistant",
        content: response.data.answer,
        sources: response.data.sources ?? [],
      };
      setTurns((prev) => [...prev, assistantTurn]);
    } catch (err) {
      const errorTurn: ChatTurn = {
        id: `e_${Date.now()}`,
        role: "assistant",
        content: formatAiErrorMessage(err, "Something went wrong. Please try again."),
        isError: true,
      };
      setTurns((prev) => [...prev, errorTurn]);
    } finally {
      setIsAsking(false);
    }
  }

  function handleAskSubmit(e: FormEvent) {
    e.preventDefault();
    void submitQuestion(question);
  }

  async function handleSearchSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = searchQuery.trim();
    if (trimmed.length < 2 || trimmed.length > 200) {
      setSearchError("Enter 2 to 200 characters to search.");
      return;
    }

    setSearchError("");
    setIsSearching(true);
    try {
      const response = await api.get<SearchApiResponse>("/ai/search", {
        params: { q: trimmed },
      });
      setSearchResults(response.data.results ?? []);
      setIndexedRoomCount(response.data.indexedRoomCount ?? 0);
      setTotalRooms(response.data.totalRooms ?? 0);
      setHasSearched(true);
    } catch (err) {
      setSearchError(formatAiErrorMessage(err, "Search failed. Please try again."));
    } finally {
      setIsSearching(false);
    }
  }

  return (
    <aside
      aria-hidden={!isOpen}
      className={`border-canvas-border bg-background/95 text-foreground fixed bottom-28 right-0 top-16 z-30 flex w-[380px] max-w-[calc(100vw-0.5rem)] flex-col rounded-l-2xl border border-r-0 shadow-2xl backdrop-blur-md transition-transform duration-200 ease-out min-[900px]:bottom-16 ${
        isOpen ? "translate-x-0" : "pointer-events-none translate-x-full"
      }`}>
      <div className="border-border flex items-center justify-between border-b px-4 py-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-blue-500" />
          <span className="text-sm font-semibold">Ask AI</span>
          {isPreparing && (
            <span className="text-muted-foreground flex items-center gap-1 text-[11px]">
              <Loader2 className="h-3 w-3 animate-spin" />
              Preparing...
            </span>
          )}
        </div>
        <Button type="button" variant="ghost" size="icon-xs" onClick={onClose} aria-label="Close AI panel">
          <X className="h-4 w-4" />
        </Button>
      </div>

      <div className="flex min-h-0 flex-1 flex-col gap-3 p-3">
        <div className="border-border bg-muted/40 shrink-0 rounded-xl border">
          <button
            type="button"
            onClick={() => setIsSummaryExpanded((prev) => !prev)}
            className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left">
            <div className="flex items-center gap-2">
              <span
                className={`h-2 w-2 rounded-full ${
                  liveSummary.hasError
                    ? "bg-rose-500"
                    : liveSummary.status === "updating"
                      ? "animate-pulse bg-blue-500"
                      : liveSummary.status === "basic_only"
                        ? "bg-amber-500"
                        : "bg-emerald-500"
                }`}
              />
              <span className="text-xs font-semibold">Live summary</span>
              <Badge variant="secondary" size="sm">
                {liveSummary.hasError ? "offline" : formatSummaryStatus(liveSummary.status)}
              </Badge>
            </div>
            <div className="text-muted-foreground flex items-center gap-2 text-[11px]">
              {!liveSummary.hasError && liveSummary.secondsAgo !== null && (
                <span>{liveSummary.secondsAgo}s ago</span>
              )}
              {isSummaryExpanded ? (
                <ChevronUp className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
            </div>
          </button>

          {isSummaryExpanded && (
            <div className="border-border max-h-28 overflow-y-auto border-t px-3 py-2">
              {liveSummary.hasError ? (
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="text-rose-500 dark:text-rose-400">AI summary offline</span>
                  <Button
                    type="button"
                    size="xs"
                    variant="outline"
                    onClick={liveSummary.retry}
                    className="h-6 gap-1 px-2 text-[11px]">
                    <RefreshCw className="h-3 w-3" />
                    Retry
                  </Button>
                </div>
              ) : (
                <p className="text-muted-foreground whitespace-pre-wrap text-xs leading-relaxed">
                  {liveSummary.summary || "Reading board..."}
                </p>
              )}
            </div>
          )}
        </div>

        <Tabs value={activeTab} onValueChange={setActiveTab} className="flex min-h-0 flex-1 flex-col gap-2.5">
          <TabsList className="w-full shrink-0">
            <TabsTrigger value="ask" className="flex-1">
              Ask
            </TabsTrigger>
            <TabsTrigger value="search" className="flex-1">
              Search
            </TabsTrigger>
          </TabsList>

          <TabsContent value="ask" className="flex min-h-0 flex-1 flex-col gap-2.5">
            <div className="flex shrink-0 flex-wrap gap-1.5">
              {SUGGESTION_CHIPS.map((chip) => (
                <button
                  key={chip}
                  type="button"
                  disabled={isPreparing || isAsking}
                  onClick={() => void submitQuestion(chip)}
                  className="border-border bg-muted/60 text-foreground hover:bg-muted rounded-full border px-2.5 py-1 text-[11px] transition-colors disabled:opacity-50">
                  {chip}
                </button>
              ))}
            </div>

            <div className="border-border bg-muted/30 min-h-0 flex-1 space-y-3 overflow-y-auto rounded-lg border p-3">
              {isPreparing && turns.length === 0 ? (
                <div className="text-muted-foreground flex items-center justify-center gap-2 py-8 text-xs">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Preparing...</span>
                </div>
              ) : turns.length === 0 && !isAsking ? (
                <p className="text-muted-foreground py-8 text-center text-xs">
                  Ask about what is drawn on the board, text labels, or chat messages.
                </p>
              ) : (
                turns.map((turn) => (
                  <div
                    key={turn.id}
                    className={`flex flex-col gap-1.5 ${turn.role === "user" ? "items-end" : "items-start"}`}>
                    <div
                      className={`max-w-[92%] rounded-lg px-3 py-2 text-xs leading-relaxed ${
                        turn.role === "user"
                          ? "bg-primary text-primary-foreground"
                          : turn.isError
                            ? "border border-red-200 bg-red-50 text-red-600 dark:border-red-900 dark:bg-red-950/60 dark:text-red-400"
                            : "bg-muted text-foreground"
                      }`}>
                      {turn.content}
                    </div>

                    {turn.sources && turn.sources.length > 0 && (
                      <div className="w-full space-y-1.5 pt-1">
                        <div className="text-muted-foreground text-[11px] font-medium">Sources</div>
                        {turn.sources.map((src) => (
                          <div
                            key={`${turn.id}_${src.n}_${src.sourceId}`}
                            className="border-border bg-background rounded-md border p-2 text-[11px]">
                            <div className="mb-1 flex items-center justify-between gap-2">
                              <div className="flex items-center gap-1.5">
                                <Badge variant="secondary" size="sm">
                                  [{src.n}]
                                </Badge>
                                <span className="text-muted-foreground font-medium">
                                  {formatSourceType(src.sourceType)}
                                </span>
                              </div>
                              <span className="text-muted-foreground">
                                {Math.round(src.similarity * 100)}%
                              </span>
                            </div>
                            <p className="text-muted-foreground line-clamp-2">{src.snippet}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}

              {isAsking && (
                <div className="text-muted-foreground flex items-center gap-2 text-xs">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Thinking... this can take up to a minute on CPU</span>
                </div>
              )}
              <div ref={endRef} />
            </div>

            <form onSubmit={handleAskSubmit} className="flex shrink-0 items-center gap-2">
              <Input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={isPreparing ? "Preparing..." : "Ask about this board..."}
                disabled={isPreparing || isAsking}
                className="flex-1"
              />
              <Button
                type="submit"
                size="sm"
                disabled={isPreparing || isAsking || !question.trim()}
                aria-label="Send">
                {isAsking ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              </Button>
            </form>
          </TabsContent>

          <TabsContent value="search" className="flex min-h-0 flex-1 flex-col gap-3">
            <form onSubmit={handleSearchSubmit} className="flex shrink-0 items-center gap-2">
              <Input
                type="search"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  if (searchError) setSearchError("");
                }}
                placeholder="Search across your rooms..."
                disabled={isSearching}
                maxLength={200}
                className="flex-1"
              />
              <Button type="submit" size="sm" disabled={isSearching || searchQuery.trim().length < 2}>
                {isSearching ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
              </Button>
            </form>

            {searchError && (
              <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-400">
                {searchError}
              </div>
            )}

            {hasSearched && indexedRoomCount === 0 && (
              <div className="text-muted-foreground rounded-md border border-dashed px-3 py-2 text-xs">
                {totalRooms === 0
                  ? "You don't own any rooms yet."
                  : "Index your rooms first to search across them."}
              </div>
            )}

            {hasSearched && indexedRoomCount !== 0 && searchResults.length === 0 && !searchError && (
              <div className="text-muted-foreground rounded-md border border-dashed px-3 py-3 text-center text-xs">
                No matching rooms found.
              </div>
            )}

            <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
              {searchResults.map((item) => {
                const topHit = item.hits[0];
                return (
                  <Card key={item.roomId} className="border-border bg-card/70 shadow-none">
                    <CardContent className="space-y-2 p-3">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-sm font-semibold">{item.roomSlug}</span>
                          <Badge variant="secondary" size="sm">
                            {Math.round(item.bestSimilarity * 100)}%
                          </Badge>
                        </div>
                        <Button
                          type="button"
                          size="xs"
                          variant="outline"
                          onClick={() => {
                            onClose();
                            router.push(`/rooms/${item.roomSlug}`);
                          }}>
                          <span>Open</span>
                          <ExternalLink className="h-3 w-3" />
                        </Button>
                      </div>
                      {topHit && (
                        <p className="text-muted-foreground line-clamp-2 text-xs leading-relaxed">
                          {topHit.snippet}
                        </p>
                      )}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          </TabsContent>
        </Tabs>
      </div>
    </aside>
  );
}
