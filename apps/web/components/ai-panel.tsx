"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useRef, useState } from "react";

import axios from "axios";
import { ChevronDown, ChevronUp, Loader2, RefreshCw, Send, Sparkles, X } from "lucide-react";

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

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: AskSource[];
  isError?: boolean;
}

export interface AiPanelProps {
  roomId: string;
  isOpen: boolean;
  onClose: () => void;
  liveSummary: LiveSummaryState;
  /** Called when AI generates shapes to add to the canvas */
  onAddAiShapes?: (shapes: unknown[]) => void;
  /** Currently selected shape IDs from canvas */
  selectedShapeIds?: string[];
  /** WebSocket ref for sending ai_status notifications */
  socketRef?: React.RefObject<WebSocket | null>;
  /** Current user name for notifications */
  userName?: string;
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

// ----- Job polling helper -----
interface JobResult {
  id: string;
  status: "queued" | "running" | "done" | "error";
  progress: string;
  result: unknown;
  error: string;
}

function useJobPoller(jobId: string | null, intervalMs = 2000) {
  const [job, setJob] = useState<JobResult | null>(null);
  const [polling, setPolling] = useState(false);

  useEffect(() => {
    if (!jobId) {
      setJob(null);
      setPolling(false);
      return;
    }

    setPolling(true);
    let cancelled = false;

    const poll = async () => {
      try {
        const res = await api.get<JobResult>(`/ai/jobs/${jobId}`);
        if (cancelled) return;
        setJob(res.data);
        if (res.data.status === "done" || res.data.status === "error") {
          setPolling(false);
          return;
        }
      } catch {
        if (cancelled) return;
        setPolling(false);
      }
    };

    void poll();
    const timer = setInterval(() => void poll(), intervalMs);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [jobId, intervalMs]);

  return { job, polling };
}

// ----- Summarize Result types -----
interface SummarizeResult {
  summary: string;
  key_points: string[];
  action_items: { task: string; owner: string | null }[];
  open_questions: string[];
}

function summaryToMarkdown(result: SummarizeResult): string {
  const lines: string[] = ["## Room Summary", "", result.summary, ""];
  if (result.key_points.length > 0) {
    lines.push("### Key Points");
    result.key_points.forEach((p) => lines.push(`- ${p}`));
    lines.push("");
  }
  if (result.action_items.length > 0) {
    lines.push("### Action Items");
    result.action_items.forEach((a) => {
      const owner = a.owner ? ` (@${a.owner})` : "";
      lines.push(`- [ ] ${a.task}${owner}`);
    });
    lines.push("");
  }
  if (result.open_questions.length > 0) {
    lines.push("### Open Questions");
    result.open_questions.forEach((q) => lines.push(`- ${q}`));
    lines.push("");
  }
  return lines.join("\n");
}

// ----- Main Component -----
export function AiPanel({
  roomId,
  isOpen,
  onClose,
  liveSummary,
  onAddAiShapes,
  selectedShapeIds = [],
  socketRef,
  userName,
}: AiPanelProps) {
  const router = useRouter();
  const [activeTab, setActiveTab] = useState<string>("ask");
  const [isSummaryExpanded, setIsSummaryExpanded] = useState(true);
  const [isPreparing, setIsPreparing] = useState(false);
  const [hasPrepared, setHasPrepared] = useState(false);

  // Ask tab state
  const [question, setQuestion] = useState("");
  const [isAsking, setIsAsking] = useState(false);
  const [turns, setTurns] = useState<ChatTurn[]>([]);

  // Summarize state
  const [summarizeJobId, setSummarizeJobId] = useState<string | null>(null);
  const [summarizeResult, setSummarizeResult] = useState<SummarizeResult | null>(null);
  const [summarizeError, setSummarizeError] = useState("");
  const [checkedItems, setCheckedItems] = useState<Set<number>>(new Set());

  // Generate diagram state
  const [diagramPrompt, setDiagramPrompt] = useState("");
  const [generateJobId, setGenerateJobId] = useState<string | null>(null);
  const [generateError, setGenerateError] = useState("");
  const [generateDone, setGenerateDone] = useState(false);

  // Explain state
  const [explainJobId, setExplainJobId] = useState<string | null>(null);
  const [explainResult, setExplainResult] = useState<string | null>(null);
  const [explainError, setExplainError] = useState("");

  const indexPromiseRef = useRef<Promise<void> | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  // Job pollers
  const { job: summarizeJob } = useJobPoller(summarizeJobId);
  const { job: generateJob } = useJobPoller(generateJobId);
  const { job: explainJob } = useJobPoller(explainJobId);

  // Handle summarize job completion
  useEffect(() => {
    if (summarizeJob?.status === "done" && summarizeJob.result) {
      const r = summarizeJob.result as SummarizeResult;
      setSummarizeResult(r);
      setSummarizeJobId(null);
      setCheckedItems(new Set());
    } else if (summarizeJob?.status === "error") {
      setSummarizeError(summarizeJob.error || "Summarization failed");
      setSummarizeJobId(null);
    }
  }, [summarizeJob]);

  // Handle generate job completion
  useEffect(() => {
    if (generateJob?.status === "done" && generateJob.result) {
      const r = generateJob.result as { shapes?: unknown[]; summary?: string };
      if (r.shapes && Array.isArray(r.shapes) && onAddAiShapes) {
        onAddAiShapes(r.shapes);
        setGenerateDone(true);

        // Send ai_generate_result notification
        if (socketRef?.current?.readyState === WebSocket.OPEN) {
          socketRef.current.send(
            JSON.stringify({
              name: userName || "Anonymous",
              type: "ai_generate_result",
              roomId,
              payload: { roomId, count: r.shapes.length },
            })
          );
        }
      }
      setGenerateJobId(null);
    } else if (generateJob?.status === "error") {
      setGenerateError(generateJob.error || "Diagram generation failed");
      setGenerateJobId(null);
    }
  }, [generateJob, onAddAiShapes, socketRef, userName, roomId]);

  // Handle explain job completion
  useEffect(() => {
    if (explainJob?.status === "done" && explainJob.result) {
      const r = explainJob.result as { explanation?: string };
      setExplainResult(r.explanation || JSON.stringify(explainJob.result));
      setExplainJobId(null);
    } else if (explainJob?.status === "error") {
      setExplainError(explainJob.error || "Explanation failed");
      setExplainJobId(null);
    }
  }, [explainJob]);

  // Index room on open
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

  // ----- Ask handlers -----
  async function submitQuestion(rawQuestion: string) {
    const trimmed = rawQuestion.trim();
    if (!trimmed || isAsking) return;

    // Handle /ai draw shortcut
    if (trimmed.toLowerCase().startsWith("/ai draw ")) {
      const prompt = trimmed.slice(9).trim();
      if (prompt) {
        setActiveTab("tools");
        setDiagramPrompt(prompt);
        void handleGenerateDiagram(prompt);
        return;
      }
    }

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

  // ----- Summarize handler -----
  async function handleSummarize() {
    setSummarizeResult(null);
    setSummarizeError("");
    setCheckedItems(new Set());
    try {
      const res = await api.post<{ jobId: string }>("/ai/summarize-room", { roomId });
      setSummarizeJobId(res.data.jobId);
    } catch (err) {
      setSummarizeError(formatAiErrorMessage(err, "Could not start summarization."));
    }
  }

  // ----- Generate diagram handler -----
  async function handleGenerateDiagram(promptOverride?: string) {
    const prompt = (promptOverride || diagramPrompt).trim();
    if (!prompt) return;
    setGenerateError("");
    setGenerateDone(false);

    // Send ai_status started notification
    if (socketRef?.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(
        JSON.stringify({
          name: userName || "Anonymous",
          type: "ai_status",
          roomId,
          payload: { roomId, state: "started", kind: "generate", userName: userName || "Anonymous" },
        })
      );
    }

    try {
      const res = await api.post<{ jobId: string }>("/ai/generate-diagram", { roomId, prompt });
      setGenerateJobId(res.data.jobId);
    } catch (err) {
      setGenerateError(formatAiErrorMessage(err, "Could not start diagram generation."));
      // Send ai_status error notification
      if (socketRef?.current?.readyState === WebSocket.OPEN) {
        socketRef.current.send(
          JSON.stringify({
            name: userName || "Anonymous",
            type: "ai_status",
            roomId,
            payload: { roomId, state: "error", kind: "generate", userName: userName || "Anonymous" },
          })
        );
      }
    }
  }

  function handleGenerateSubmit(e: FormEvent) {
    e.preventDefault();
    void handleGenerateDiagram();
  }

  // ----- Explain handler -----
  async function handleExplain() {
    setExplainResult(null);
    setExplainError("");
    try {
      const res = await api.post<{ jobId: string }>("/ai/explain", {
        roomId,
        selection: selectedShapeIds,
      });
      setExplainJobId(res.data.jobId);
    } catch (err) {
      setExplainError(formatAiErrorMessage(err, "Could not start explanation."));
    }
  }

  // Selection helpers
  const hasSelection = selectedShapeIds.length > 0;

  const DIAGRAM_CHIPS = ["3-tier web architecture", "Login flow", "CI/CD pipeline"] as const;

  return (
    <aside
      aria-hidden={!isOpen}
      className={`border-canvas-border bg-background/95 text-foreground fixed bottom-28 right-0 top-16 z-30 flex w-[380px] max-w-[calc(100vw-0.5rem)] flex-col rounded-l-2xl border border-r-0 shadow-2xl backdrop-blur-md transition-transform duration-200 ease-out min-[900px]:bottom-16 ${
        isOpen ? "translate-x-0" : "pointer-events-none translate-x-full"
      }`}>
      {/* Header */}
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
        {/* Live Summary Section */}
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

        {/* Tabs: Ask + Tools */}
        <Tabs value={activeTab} onValueChange={setActiveTab} className="flex min-h-0 flex-1 flex-col gap-2.5">
          <TabsList className="w-full shrink-0">
            <TabsTrigger value="ask" className="flex-1">
              Ask
            </TabsTrigger>
            <TabsTrigger value="tools" className="flex-1">
              Tools
            </TabsTrigger>
          </TabsList>

          {/* ====== ASK TAB ====== */}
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
                  <br />
                  <span className="text-muted-foreground/70">
                    Tip: type <code>/ai draw &lt;prompt&gt;</code> to generate a diagram.
                  </span>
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

          {/* ====== TOOLS TAB ====== */}
          <TabsContent value="tools" className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto">
            {/* --- Summarize Room --- */}
            <Card className="border-border bg-card/70 shadow-none">
              <CardContent className="space-y-2 p-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold">Summarize room</span>
                  <Button
                    type="button"
                    size="xs"
                    onClick={() => void handleSummarize()}
                    disabled={!!summarizeJobId}>
                    {summarizeJobId ? (
                      <>
                        <Loader2 className="mr-1 h-3 w-3 animate-spin" />
                        {summarizeJob?.progress || "Processing..."}
                      </>
                    ) : (
                      "Summarize"
                    )}
                  </Button>
                </div>

                {summarizeError && <p className="text-xs text-red-500">{summarizeError}</p>}

                {summarizeResult && (
                  <div className="space-y-2">
                    <p className="text-xs leading-relaxed">{summarizeResult.summary}</p>

                    {summarizeResult.key_points.length > 0 && (
                      <div>
                        <span className="text-[11px] font-medium">Key points</span>
                        <ul className="mt-1 space-y-0.5">
                          {summarizeResult.key_points.map((kp, i) => (
                            <li key={i} className="text-muted-foreground text-[11px]">
                              • {kp}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {summarizeResult.action_items.length > 0 && (
                      <div>
                        <span className="text-[11px] font-medium">Action items</span>
                        <ul className="mt-1 space-y-1">
                          {summarizeResult.action_items.map((item, i) => (
                            <li key={i} className="flex items-start gap-1.5 text-[11px]">
                              <input
                                type="checkbox"
                                checked={checkedItems.has(i)}
                                onChange={() =>
                                  setCheckedItems((prev) => {
                                    const next = new Set(prev);
                                    if (next.has(i)) next.delete(i);
                                    else next.add(i);
                                    return next;
                                  })
                                }
                                className="mt-0.5 h-3 w-3 shrink-0"
                              />
                              <span className={checkedItems.has(i) ? "line-through opacity-50" : ""}>
                                {item.task}
                                {item.owner && <span className="text-muted-foreground"> ({item.owner})</span>}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {summarizeResult.open_questions.length > 0 && (
                      <div>
                        <span className="text-[11px] font-medium">Open questions</span>
                        <ul className="mt-1 space-y-0.5">
                          {summarizeResult.open_questions.map((q, i) => (
                            <li key={i} className="text-muted-foreground text-[11px]">
                              ? {q}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <Button
                      type="button"
                      size="xs"
                      variant="outline"
                      onClick={() => {
                        void navigator.clipboard.writeText(summaryToMarkdown(summarizeResult));
                      }}
                      className="text-[11px]">
                      Copy as Markdown
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* --- Generate Diagram --- */}
            <Card className="border-border bg-card/70 shadow-none">
              <CardContent className="space-y-2 p-3">
                <span className="text-xs font-semibold">Generate diagram</span>
                <div className="flex flex-wrap gap-1">
                  {DIAGRAM_CHIPS.map((chip) => (
                    <button
                      key={chip}
                      type="button"
                      disabled={!!generateJobId}
                      onClick={() => {
                        setDiagramPrompt(chip);
                        void handleGenerateDiagram(chip);
                      }}
                      className="border-border bg-muted/60 text-foreground hover:bg-muted rounded-full border px-2 py-0.5 text-[11px] transition-colors disabled:opacity-50">
                      {chip}
                    </button>
                  ))}
                </div>
                <form onSubmit={handleGenerateSubmit} className="flex items-center gap-2">
                  <Input
                    type="text"
                    value={diagramPrompt}
                    onChange={(e) => setDiagramPrompt(e.target.value)}
                    placeholder="Describe a diagram..."
                    disabled={!!generateJobId}
                    maxLength={300}
                    className="flex-1 text-xs"
                  />
                  <Button type="submit" size="xs" disabled={!!generateJobId || !diagramPrompt.trim()}>
                    {generateJobId ? <Loader2 className="h-3 w-3 animate-spin" /> : "Generate"}
                  </Button>
                </form>

                {generateJobId && (
                  <p className="text-muted-foreground flex items-center gap-1 text-[11px]">
                    <Loader2 className="h-3 w-3 animate-spin" />
                    {generateJob?.progress || "Generating diagram..."}
                  </p>
                )}

                {generateError && <p className="text-xs text-red-500">{generateError}</p>}

                {generateDone && (
                  <p className="text-xs text-emerald-600 dark:text-emerald-400">
                    Diagram added to canvas. Use Ctrl+Z to undo.
                  </p>
                )}
              </CardContent>
            </Card>

            {/* --- Explain Selected --- */}
            <Card className="border-border bg-card/70 shadow-none">
              <CardContent className="space-y-2 p-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold">Explain selected</span>
                  <Button
                    type="button"
                    size="xs"
                    onClick={() => void handleExplain()}
                    disabled={!hasSelection || !!explainJobId}>
                    {explainJobId ? <Loader2 className="mr-1 h-3 w-3 animate-spin" /> : null}
                    Explain
                  </Button>
                </div>
                {!hasSelection && (
                  <p className="text-muted-foreground text-[11px]">
                    Select one or more shapes on the canvas first.
                  </p>
                )}

                {explainJobId && (
                  <p className="text-muted-foreground flex items-center gap-1 text-[11px]">
                    <Loader2 className="h-3 w-3 animate-spin" />
                    {explainJob?.progress || "Analyzing shapes..."}
                  </p>
                )}

                {explainError && <p className="text-xs text-red-500">{explainError}</p>}

                {explainResult && <p className="text-xs leading-relaxed">{explainResult}</p>}
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>
    </aside>
  );
}
