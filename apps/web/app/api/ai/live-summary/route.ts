import { NextRequest, NextResponse } from "next/server";

import { IndexRoomSchema } from "@repo/zod/type";

import {
  AI_PROXY_TIMEOUT_MS,
  formatValidationMessage,
  forwardAuthenticatedAiPost,
  resolveExistingRoomId,
} from "@/lib/ai-proxy";
import { isAuthError, verifyAuth } from "@/lib/auth-middleware";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  const authResult = verifyAuth(request);
  if (isAuthError(authResult)) {
    return authResult;
  }

  const rawRoomId = request.nextUrl.searchParams.get("roomId") ?? "";
  const parsed = IndexRoomSchema.safeParse({ roomId: rawRoomId });
  if (!parsed.success) {
    return NextResponse.json(
      {
        success: false,
        error: formatValidationMessage(parsed.error.issues),
      },
      { status: 400 }
    );
  }

  const roomIdOrError = await resolveExistingRoomId(parsed.data.roomId);
  if (roomIdOrError instanceof NextResponse) {
    return roomIdOrError;
  }

  return forwardAuthenticatedAiPost(
    authResult,
    "/live-summary",
    { roomId: roomIdOrError },
    AI_PROXY_TIMEOUT_MS
  );
}
