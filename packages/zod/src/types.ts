import { z } from "zod";

export const UserType = z.object({
  name: z.string(),
  password: z.string(),
  email: z.string(),
});

export const AskSchema = z.object({
  roomId: z.string().trim().min(1, "roomId is required"),
  question: z.string().trim().min(1, "question is required"),
});

export const GenerateDiagramSchema = z.object({
  roomId: z.string().trim().min(1, "roomId is required"),
  prompt: z.string().trim().min(1, "prompt is required"),
});

export const ExplainSchema = z.object({
  roomId: z.string().trim().min(1, "roomId is required"),
  selection: z.array(z.string().min(1)).min(1, "selection must not be empty"),
});

export const SummarizeRoomSchema = z.object({
  roomId: z.string().trim().min(1, "roomId is required"),
});

export const IndexRoomSchema = z.object({
  roomId: z.string().trim().min(1, "roomId is required"),
});
