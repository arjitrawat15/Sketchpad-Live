import { NextRequest, NextResponse } from "next/server";

import { AskSchema } from "@repo/zod/type";

import {
  AI_ASK_TIMEOUT_MS,
  authenticateAndParseBody,
  forwardAuthenticatedAiPost,
  resolveExistingRoomId,
} from "@/lib/ai-proxy";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const authAndBody = await authenticateAndParseBody(request, AskSchema);
  if (authAndBody instanceof NextResponse) {
    return authAndBody;
  }

  const roomIdOrError = await resolveExistingRoomId(authAndBody.data.roomId);
  if (roomIdOrError instanceof NextResponse) {
    return roomIdOrError;
  }

  return forwardAuthenticatedAiPost(
    authAndBody.user,
    "/ask",
    {
      roomId: roomIdOrError,
      question: authAndBody.data.question,
    },
    AI_ASK_TIMEOUT_MS
  );
}
