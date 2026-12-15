import { NextRequest, NextResponse } from "next/server";

import { AuthUser, isAuthError, verifyAuth } from "@/lib/auth-middleware";

const DEFAULT_AI_SERVICE_URL = "http://localhost:8000";
const AI_PROXY_TIMEOUT_MS = 30_000;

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

function formatValidationMessage(issues: Array<{ path: PropertyKey[]; message: string }>): string {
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

async function fetchAiService(
  targetPath: string,
  init: RequestInit,
  timeoutMs = AI_PROXY_TIMEOUT_MS
): Promise<NextResponse> {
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
      return NextResponse.json(body, { status: response.status });
    }

    const text = await response.text();
    if (response.ok) {
      return NextResponse.json({ success: true, data: text }, { status: response.status });
    }

    return NextResponse.json(
      { success: false, error: "Upstream AI service returned an unexpected response" },
      { status: response.status }
    );
  } catch (error: unknown) {
    if (error instanceof Error && error.name === "AbortError") {
      return NextResponse.json({ success: false, error: "AI service request timed out" }, { status: 504 });
    }

    return NextResponse.json({ success: false, error: "AI service unavailable" }, { status: 503 });
  } finally {
    clearTimeout(timeoutId);
  }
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
 * Forwards an already-authenticated and validated JSON payload to the AI service.
 */
export async function forwardAuthenticatedAiPost(
  user: AuthUser,
  targetPath: string,
  payload: unknown
): Promise<NextResponse> {
  const internalApiKey = process.env.INTERNAL_API_KEY?.trim();
  if (!internalApiKey) {
    return NextResponse.json({ success: false, error: "AI service unavailable" }, { status: 503 });
  }

  return fetchAiService(targetPath, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Internal-Token": internalApiKey,
      "X-User-Id": user.id,
      "X-User-Email": user.email,
    },
    body: JSON.stringify(payload),
  });
}

/**
 * Verifies the caller's Bearer JWT, validates the JSON body with Zod, and proxies to the AI service.
 */
export async function proxyAiPost<T>(
  request: NextRequest,
  targetPath: string,
  schema: SafeParseSchema<T>
): Promise<NextResponse> {
  const result = await authenticateAndParseBody(request, schema);
  if (result instanceof NextResponse) {
    return result;
  }

  return forwardAuthenticatedAiPost(result.user, targetPath, result.data);
}

/**
 * Verifies the caller's Bearer JWT, validates query parameters with Zod, and proxies GET to the AI service.
 */
export async function proxyAiGet<T extends Record<string, string>>(
  request: NextRequest,
  targetPath: string,
  schema: SafeParseSchema<T>
): Promise<NextResponse> {
  const authResult = verifyAuth(request);
  if (isAuthError(authResult)) {
    return authResult;
  }

  const queryObject = Object.fromEntries(request.nextUrl.searchParams.entries());
  const parsed = schema.safeParse(queryObject);
  if (!parsed.success) {
    return NextResponse.json(
      {
        success: false,
        error: formatValidationMessage(parsed.error.issues),
      },
      { status: 400 }
    );
  }

  const internalApiKey = process.env.INTERNAL_API_KEY?.trim();
  if (!internalApiKey) {
    return NextResponse.json({ success: false, error: "AI service unavailable" }, { status: 503 });
  }

  const queryString = new URLSearchParams(parsed.data).toString();
  const pathWithQuery = queryString ? `${targetPath}?${queryString}` : targetPath;

  return fetchAiService(pathWithQuery, {
    method: "GET",
    headers: {
      "X-Internal-Token": internalApiKey,
      "X-User-Id": authResult.id,
      "X-User-Email": authResult.email,
    },
  });
}
