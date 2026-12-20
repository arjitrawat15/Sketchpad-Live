import { NextRequest, NextResponse } from "next/server";

import { prisma } from "@repo/prisma/client";

import { AuthUser, isAuthError, verifyAuth } from "@/lib/auth-middleware";

const DEFAULT_AI_SERVICE_URL = "http://localhost:8000";
export const AI_PROXY_TIMEOUT_MS = 30_000;
export const AI_ASK_TIMEOUT_MS = 120_000;

export interface SafeParseSchema<T = unknown> {
  safeParse(input: unknown):
    | { success: true; data: T }
    | {
        success: false;
        error: {
          issues: Array<{ path: PropertyKey[]; message: string }>;
        };
      };
}

function getAiServiceBaseUrl(): string {
  const configured = process.env.AI_SERVICE_URL?.trim();
  const baseUrl = configured || DEFAULT_AI_SERVICE_URL;
  return baseUrl.replace(/\/+$/, "");
}

export function formatValidationMessage(issues: Array<{ path: PropertyKey[]; message: string }>): string {
  if (issues.length === 0) {
    return "Invalid request input";
  }

  return issues
    .map((issue) => {
      const path = issue.path.map(String).join(".");
      return path ? `${path}: ${issue.message}` : issue.message;
    })
    .join("; ");
}

async function fetchAiServiceRaw(
  targetPath: string,
  init: RequestInit,
  timeoutMs = AI_PROXY_TIMEOUT_MS
): Promise<{ ok: true; status: number; data: unknown } | { ok: false; response: NextResponse }> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const url = `${getAiServiceBaseUrl()}${targetPath}`;
    const response = await fetch(url, {
      ...init,
      cache: "no-store",
      signal: controller.signal,
    });

    const contentType = response.headers.get("content-type") ?? "";
    if (contentType.includes("application/json")) {
      const body: unknown = await response.json();
      if (response.ok) {
        return { ok: true, status: response.status, data: body };
      }
      return { ok: false, response: NextResponse.json(body, { status: response.status }) };
    }

    const text = await response.text();
    if (response.ok) {
      return { ok: true, status: response.status, data: { success: true, data: text } };
    }

    return {
      ok: false,
      response: NextResponse.json(
        { success: false, error: "Upstream AI service returned an unexpected response" },
        { status: response.status }
      ),
    };
  } catch (error: unknown) {
    if (error instanceof Error && error.name === "AbortError") {
      return {
        ok: false,
        response: NextResponse.json(
          { success: false, error: "AI service request timed out" },
          { status: 504 }
        ),
      };
    }

    return {
      ok: false,
      response: NextResponse.json({ success: false, error: "AI service unavailable" }, { status: 503 }),
    };
  } finally {
    clearTimeout(timeoutId);
  }
}

async function fetchAiService(
  targetPath: string,
  init: RequestInit,
  timeoutMs = AI_PROXY_TIMEOUT_MS
): Promise<NextResponse> {
  const result = await fetchAiServiceRaw(targetPath, init, timeoutMs);
  if (!result.ok) {
    return result.response;
  }
  return NextResponse.json(result.data, { status: result.status });
}

/**
 * Proxies unauthenticated health checks to the AI service, returning 503 when unreachable.
 */
export async function proxyAiHealth(): Promise<NextResponse> {
  const response = await fetchAiService("/health", { method: "GET" });
  if (response.status >= 500) {
    return NextResponse.json({ success: false, error: "AI service unavailable" }, { status: 503 });
  }
  return response;
}

/**
 * Parses and validates a JSON request body after verifying Bearer JWT authentication.
 */
export async function authenticateAndParseBody<T>(
  request: NextRequest,
  schema: SafeParseSchema<T>
): Promise<{ user: AuthUser; data: T } | NextResponse> {
  const authResult = verifyAuth(request);
  if (isAuthError(authResult)) {
    return authResult;
  }

  let rawBody: unknown;
  try {
    rawBody = await request.json();
  } catch {
    return NextResponse.json({ success: false, error: "Invalid JSON request body" }, { status: 400 });
  }

  const parsed = schema.safeParse(rawBody);
  if (!parsed.success) {
    return NextResponse.json(
      {
        success: false,
        error: formatValidationMessage(parsed.error.issues),
      },
      { status: 400 }
    );
  }

  return { user: authResult, data: parsed.data };
}

/**
 * Verifies a room exists by id or slug and returns its canonical UUID.
 */
export async function resolveExistingRoomId(roomIdOrSlug: string): Promise<string | NextResponse> {
  try {
    const room = await prisma.room.findFirst({
      where: {
        OR: [{ id: roomIdOrSlug }, { slug: roomIdOrSlug }],
      },
      select: {
        id: true,
      },
    });

    if (!room) {
      return NextResponse.json({ success: false, error: "Room not found" }, { status: 404 });
    }

    return room.id;
  } catch (error) {
    console.error("Room lookup error:", error);
    return NextResponse.json({ success: false, error: "Failed to verify room" }, { status: 500 });
  }
}

/**
 * Calls the AI service with an authenticated user's headers and returns parsed JSON or an error response.
 */
export async function callAiServiceJson<T>(
  user: AuthUser,
  targetPath: string,
  payload: unknown,
  timeoutMs = AI_PROXY_TIMEOUT_MS
): Promise<{ ok: true; status: number; data: T } | { ok: false; response: NextResponse }> {
  const internalApiKey = process.env.INTERNAL_API_KEY?.trim();
  if (!internalApiKey) {
    return {
      ok: false,
      response: NextResponse.json({ success: false, error: "AI service unavailable" }, { status: 503 }),
    };
  }

  const result = await fetchAiServiceRaw(
    targetPath,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Internal-Token": internalApiKey,
        "X-User-Id": user.id,
        "X-User-Email": user.email,
      },
      body: JSON.stringify(payload),
    },
    timeoutMs
  );

  if (!result.ok) {
    return result;
  }

  return { ok: true, status: result.status, data: result.data as T };
}

/**
 * Forwards an already-authenticated and validated JSON payload to the AI service.
 */
export async function forwardAuthenticatedAiPost(
  user: AuthUser,
  targetPath: string,
  payload: unknown,
  timeoutMs = AI_PROXY_TIMEOUT_MS
): Promise<NextResponse> {
  const result = await callAiServiceJson(user, targetPath, payload, timeoutMs);
  if (!result.ok) {
    return result.response;
  }
  return NextResponse.json(result.data, { status: result.status });
}

/**
 * Verifies the caller's Bearer JWT, validates the JSON body with Zod, and proxies to the AI service.
 */
export async function proxyAiPost<T>(
  request: NextRequest,
  targetPath: string,
  schema: SafeParseSchema<T>,
  timeoutMs = AI_PROXY_TIMEOUT_MS
): Promise<NextResponse> {
  const result = await authenticateAndParseBody(request, schema);
  if (result instanceof NextResponse) {
    return result;
  }

  return forwardAuthenticatedAiPost(result.user, targetPath, result.data, timeoutMs);
}
