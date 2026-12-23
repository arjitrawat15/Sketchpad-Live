import { NextRequest, NextResponse } from "next/server";

import { GenerateDiagramSchema } from "@repo/zod/type";

import {
  AI_ASK_TIMEOUT_MS,
  authenticateAndParseBody,
  callAiServiceJson,
  resolveExistingRoomId,
} from "@/lib/ai-proxy";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const authAndBody = await authenticateAndParseBody(request, GenerateDiagramSchema);
  if (authAndBody instanceof NextResponse) {
    return authAndBody;
  }

  if (authAndBody.data.prompt.length > 300) {
    return NextResponse.json(
      { success: false, error: "Prompt must be 300 characters or less" },
      { status: 400 }
    );
  }

  const roomIdOrError = await resolveExistingRoomId(authAndBody.data.roomId);
  if (roomIdOrError instanceof NextResponse) {
    return roomIdOrError;
  }

  const result = await callAiServiceJson<{ jobId: string }>(
    authAndBody.user,
    "/generate-diagram",
    { roomId: roomIdOrError, prompt: authAndBody.data.prompt },
    AI_ASK_TIMEOUT_MS
  );

  if (!result.ok) {
    return result.response;
  }

  return NextResponse.json({ jobId: result.data.jobId });
}
