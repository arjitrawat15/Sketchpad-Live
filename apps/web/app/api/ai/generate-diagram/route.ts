import { NextRequest } from "next/server";

import { GenerateDiagramSchema } from "@repo/zod/type";

import { proxyAiPost } from "@/lib/ai-proxy";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  return proxyAiPost(request, "/generate-diagram", GenerateDiagramSchema);
}
