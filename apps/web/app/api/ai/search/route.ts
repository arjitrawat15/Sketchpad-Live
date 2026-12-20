import { NextRequest, NextResponse } from "next/server";

import { prisma } from "@repo/prisma/client";
import { SearchQuery } from "@repo/zod/type";

import { callAiServiceJson, formatValidationMessage } from "@/lib/ai-proxy";
import { isAuthError, verifyAuth } from "@/lib/auth-middleware";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

interface UpstreamSearchHit {
  sourceType: string;
  sourceId: string;
  snippet: string;
  similarity: number;
}

interface UpstreamSearchGroup {
  roomId: string;
  bestSimilarity: number;
  hits: UpstreamSearchHit[];
}

interface UpstreamSearchResponse {
  results?: UpstreamSearchGroup[];
}

export async function GET(request: NextRequest) {
  const authResult = verifyAuth(request);
  if (isAuthError(authResult)) {
    return authResult;
  }

  const rawQuery = request.nextUrl.searchParams.get("q") ?? "";
  const parsed = SearchQuery.safeParse({ q: rawQuery });
  if (!parsed.success) {
    return NextResponse.json(
      {
        success: false,
        error: formatValidationMessage(parsed.error.issues),
      },
      { status: 400 }
    );
  }

  try {
    const ownedRooms = await prisma.room.findMany({
      where: {
        adminId: authResult.id,
      },
      select: {
        id: true,
        slug: true,
      },
    });

    if (ownedRooms.length === 0) {
      return NextResponse.json({
        success: true,
        results: [],
        totalRooms: 0,
        indexedRoomCount: 0,
      });
    }

    const roomIds = ownedRooms.map((room) => room.id);
    const slugByRoomId = new Map(ownedRooms.map((room) => [room.id, room.slug]));

    const indexedRooms = await prisma.knowledgeChunk.findMany({
      where: {
        roomId: { in: roomIds },
      },
      distinct: ["roomId"],
      select: {
        roomId: true,
      },
    });
    const indexedRoomCount = indexedRooms.length;

    const upstream = await callAiServiceJson<UpstreamSearchResponse>(authResult, "/search", {
      query: parsed.data.q,
      roomIds,
      k: 8,
    });

    if (!upstream.ok) {
      return upstream.response;
    }

    const rawGroups = Array.isArray(upstream.data.results) ? upstream.data.results : [];
    const results = rawGroups.map((group) => ({
      roomId: group.roomId,
      roomSlug: slugByRoomId.get(group.roomId) ?? group.roomId,
      bestSimilarity: group.bestSimilarity,
      hits: group.hits,
    }));

    return NextResponse.json({
      success: true,
      results,
      totalRooms: ownedRooms.length,
      indexedRoomCount,
    });
  } catch (error) {
    console.error("AI search error:", error);
    return NextResponse.json({ success: false, error: "Failed to search rooms" }, { status: 500 });
  }
}
