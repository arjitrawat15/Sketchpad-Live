"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import axios from "axios";
import { ExternalLink, Loader2, Search } from "lucide-react";

import api from "@/lib/apt";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export interface RoomSearchHit {
  sourceType: string;
  sourceId: string;
  snippet: string;
  similarity: number;
}

export interface RoomSearchResult {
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

export function formatAiErrorMessage(error: unknown, fallback = "Request failed. Please try again."): string {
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

interface RoomSearchProps {
  compact?: boolean;
  onNavigate?: () => void;
}

export function RoomSearch({ compact = false, onNavigate }: RoomSearchProps) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [isSearching, setIsSearching] = useState(false);
  const [error, setError] = useState("");
  const [hasSearched, setHasSearched] = useState(false);
  const [results, setResults] = useState<RoomSearchResult[]>([]);
  const [indexedRoomCount, setIndexedRoomCount] = useState<number | null>(null);
  const [totalRooms, setTotalRooms] = useState<number>(0);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    const trimmed = query.trim();
    if (trimmed.length < 2 || trimmed.length > 200) {
      setError("Enter 2 to 200 characters to search.");
      return;
    }

    setError("");
    setIsSearching(true);
    try {
      const response = await api.get<SearchApiResponse>("/ai/search", {
        params: { q: trimmed },
      });
      setResults(response.data.results ?? []);
      setIndexedRoomCount(response.data.indexedRoomCount ?? 0);
      setTotalRooms(response.data.totalRooms ?? 0);
      setHasSearched(true);
    } catch (err) {
      setError(formatAiErrorMessage(err, "Search failed. Please try again."));
    } finally {
      setIsSearching(false);
    }
  }

  function handleOpenRoom(roomSlug: string) {
    onNavigate?.();
    router.push(`/rooms/${roomSlug}`);
  }

  return (
    <div className="space-y-3">
      <form onSubmit={handleSearch} className="flex items-center gap-2">
        <Input
          type="search"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            if (error) setError("");
          }}
          placeholder="Search across your rooms..."
          disabled={isSearching}
          maxLength={200}
          className="flex-1"
        />
        <Button type="submit" size="sm" disabled={isSearching || query.trim().length < 2}>
          {isSearching ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
          {!compact && <span>Search</span>}
        </Button>
      </form>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-400">
          {error}
        </div>
      )}

      {hasSearched && indexedRoomCount === 0 && (
        <div className="text-muted-foreground rounded-md border border-dashed px-3 py-2 text-xs">
          {totalRooms === 0
            ? "You don't own any rooms yet. Create a room first."
            : "None of your rooms are indexed yet. Index your rooms first (open a room and click Ask AI)."}
        </div>
      )}

      {hasSearched && indexedRoomCount !== 0 && results.length === 0 && !error && (
        <div className="text-muted-foreground rounded-md border border-dashed px-3 py-3 text-center text-xs">
          No matching notes or chat messages found.
        </div>
      )}

      {results.length > 0 && (
        <div className={compact ? "max-h-64 space-y-2 overflow-y-auto pr-1" : "space-y-2"}>
          {results.map((item) => {
            const topHit = item.hits[0];
            return (
              <Card key={item.roomId} className="border-border bg-card/70 shadow-none">
                <CardContent className="space-y-2 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-semibold">{item.roomSlug}</span>
                      <Badge variant="secondary" size="sm">
                        {Math.round(item.bestSimilarity * 100)}% match
                      </Badge>
                    </div>
                    <Button
                      type="button"
                      size="xs"
                      variant="outline"
                      onClick={() => handleOpenRoom(item.roomSlug)}>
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
      )}
    </div>
  );
}
