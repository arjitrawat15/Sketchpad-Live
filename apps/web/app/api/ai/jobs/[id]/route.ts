import { NextRequest, NextResponse } from "next/server";

import { isAuthError, verifyAuth } from "@/lib/auth-middleware";

const AI_SERVICE_URL = process.env.AI_SERVICE_URL?.replace(/\/+$/, "") || "http://localhost:8000";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const authResult = verifyAuth(request);
  if (isAuthError(authResult)) {
    return authResult;
  }

  const { id } = await params;
  if (!id || !id.trim()) {
    return NextResponse.json({ success: false, error: "Missing job id" }, { status: 400 });
  }

  const internalApiKey = process.env.INTERNAL_API_KEY?.trim();
  if (!internalApiKey) {
    return NextResponse.json({ success: false, error: "AI service unavailable" }, { status: 503 });
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 30_000);

  try {
    const url = `${AI_SERVICE_URL}/jobs/${encodeURIComponent(id)}`;
    const response = await fetch(url, {
      method: "GET",
      headers: {
        "X-Internal-Token": internalApiKey,
      },
      cache: "no-store",
      signal: controller.signal,
    });

    const contentType = response.headers.get("content-type") ?? "";
    if (contentType.includes("application/json")) {
      const body = await response.json();
      return NextResponse.json(body, { status: response.status });
    }

    const text = await response.text();
    return NextResponse.json({ data: text }, { status: response.status });
  } catch (error: unknown) {
    if (error instanceof Error && error.name === "AbortError") {
      return NextResponse.json({ success: false, error: "Request timed out" }, { status: 504 });
    }
    return NextResponse.json({ success: false, error: "AI service unavailable" }, { status: 503 });
  } finally {
    clearTimeout(timeoutId);
  }
}
