import { NextRequest, NextResponse } from "next/server";

import { prisma } from "@repo/prisma/client";
import { IndexRoomSchema } from "@repo/zod/type";

import { authenticateAndParseBody, forwardAuthenticatedAiPost } from "@/lib/ai-proxy";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const authAndBody = await authenticateAndParseBody(request, IndexRoomSchema);
  if (authAndBody instanceof NextResponse) {
    return authAndBody;
  }

  try {
    const room = await prisma.room.findFirst({
      where: {
        OR: [{ id: authAndBody.data.roomId }, { slug: authAndBody.data.roomId }],
      },
      select: {
        id: true,
      },
    });

    if (!room) {
      return NextResponse.json({ success: false, error: "Room not found" }, { status: 404 });
    }

    return forwardAuthenticatedAiPost(authAndBody.user, "/index-room", { roomId: room.id });
  } catch (error) {
    console.error("Index room check error:", error);
    return NextResponse.json({ success: false, error: "Failed to verify room" }, { status: 500 });
  }
}
