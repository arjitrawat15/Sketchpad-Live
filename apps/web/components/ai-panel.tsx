"use client";

import { FormEvent, useEffect, useRef, useState } from "react";

import { Loader2, Send, Sparkles, X } from "lucide-react";

import api from "@/lib/apt";

import { formatAiErrorMessage, RoomSearch } from "@/components/room-search";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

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

interface AiPanelProps {
  roomId: string;
}

function formatSourceType(sourceType: string): string {
  if (sourceType === "shape_text") return "text shape";
  if (sourceType === "chat") return "chat";
  return sourceType;
}

export function AiPanel({ roomId }: AiPanelProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<string>("ask");
  const [question, setQuestion] = useState("");
  const [isAsking, setIsAsking] = useState(false);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const hasTriggeredIndexRef = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (isOpen && !hasTriggeredIndexRef.current) {
      hasTriggeredIndexRef.current = true;
      void api.post("/ai/index-room", { roomId }).catch(() => {});
    }
  }, [isOpen, roomId]);

  useEffect(() => {
    if (isOpen && activeTab === "ask") {
      endRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [isOpen, activeTab, turns, isAsking]);

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || isAsking) return;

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

  return (
    <div className="pointer-events-none fixed bottom-16 right-4 z-20 flex flex-col items-end gap-2">
      {isOpen && (
        <Card className="border-border bg-background/95 text-foreground pointer-events-auto w-80 max-w-[calc(100vw-2rem)] shadow-2xl backdrop-blur sm:w-96">
          <CardHeader className="border-border flex flex-row items-center justify-between space-y-0 border-b px-4 py-3">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-blue-500" />
              <CardTitle className="text-sm font-semibold">Sketchpad AI</CardTitle>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="icon-xs"
              onClick={() => setIsOpen(false)}
              aria-label="Close AI panel">
              <X className="h-4 w-4" />
            </Button>
          </CardHeader>

          <CardContent className="p-3">
            <Tabs value={activeTab} onValueChange={setActiveTab} className="gap-3">
              <TabsList className="w-full">
                <TabsTrigger value="ask" className="flex-1">
                  Ask
                </TabsTrigger>
                <TabsTrigger value="search" className="flex-1">
                  Search
                </TabsTrigger>
              </TabsList>

              <TabsContent value="ask" className="space-y-3">
                <div className="border-border bg-muted/30 max-h-72 min-h-40 space-y-3 overflow-y-auto rounded-lg border p-3">
                  {turns.length === 0 && !isAsking ? (
                    <p className="text-muted-foreground py-8 text-center text-xs">
                      Ask a question about this room&apos;s chat messages or text shapes.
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

                <form onSubmit={handleAsk} className="flex items-center gap-2">
                  <Input
                    type="text"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Ask about this board..."
                    disabled={isAsking}
                    className="flex-1"
                  />
                  <Button type="submit" size="sm" disabled={isAsking || !question.trim()} aria-label="Send">
                    {isAsking ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                  </Button>
                </form>
              </TabsContent>

              <TabsContent value="search">
                <RoomSearch compact onNavigate={() => setIsOpen(false)} />
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>
      )}

      <Button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="pointer-events-auto gap-2 rounded-full shadow-lg">
        <Sparkles className="h-4 w-4" />
        <span>Ask AI</span>
      </Button>
    </div>
  );
}
