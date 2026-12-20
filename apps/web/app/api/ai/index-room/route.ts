import { NextRequest, NextResponse } from "next/server";

import { IndexRoomSchema } from "@repo/zod/type";

import { authenticateAndParseBody, forwardAuthenticatedAiPost, resolveExistingRoomId } from "@/lib/ai-proxy";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const authAndBody = await authenticateAndParseBody(request, IndexRoomSchema);
  if (authAndBody instanceof NextResponse) {
    return authAndBody;
  }

  const roomIdOrError = await resolveExistingRoomId(authAndBody.data.roomId);
  if (roomIdOrError instanceof NextResponse) {
    return roomIdOrError;
  }

  return forwardAuthenticatedAiPost(authAndBody.user, "/index-room", { roomId: roomIdOrError });
}
