import { proxyAiHealth } from "@/lib/ai-proxy";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET() {
  return proxyAiHealth();
}
