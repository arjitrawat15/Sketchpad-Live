import { NextRequest } from "next/server";

import { SearchQuery } from "@repo/zod/type";

import { proxyAiGet } from "@/lib/ai-proxy";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  return proxyAiGet(request, "/search", SearchQuery);
}
