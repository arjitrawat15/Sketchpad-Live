import { NextRequest, NextResponse } from "next/server";

import { ExplainSchema } from "@repo/zod/type";

import {
  AI_ASK_TIMEOUT_MS,
  authenticateAndParseBody,
  callAiServiceJson,
  resolveExistingRoomId,
} from "@/lib/ai-proxy";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const authAndBody = await authenticateAndParseBody(request, ExplainSchema);
  if (authAndBody instanceof NextResponse) {
    return authAndBody;
  }

  const roomIdOrError = await resolveExistingRoomId(authAndBody.data.roomId);
  if (roomIdOrError instanceof NextResponse) {
    return roomIdOrError;
  }

  const result = await callAiServiceJson<{ jobId: string }>(
    authAndBody.user,
    "/explain",
    { roomId: roomIdOrError, selection: authAndBody.data.selection },
    AI_ASK_TIMEOUT_MS
  );

  if (!result.ok) {
    return result.response;
  }

  return NextResponse.json({ jobId: result.data.jobId });
}
