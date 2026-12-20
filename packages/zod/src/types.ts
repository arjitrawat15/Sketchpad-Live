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

export const CleanupSketchSchema = z.object({
  roomId: z.string().trim().min(1, "roomId is required"),
  shapeId: z.string().trim().min(1, "shapeId is required"),
});

export const ExplainSchema = z.object({
  roomId: z.string().trim().min(1, "roomId is required"),
  selection: z.union([
    z.string().trim().min(1, "selection is required"),
    z.array(z.unknown()).min(1, "selection must not be empty"),
    z
      .record(z.string(), z.unknown())
      .refine((value) => Object.keys(value).length > 0, { message: "selection must not be empty" }),
  ]),
});

export const SummarizeRoomSchema = z.object({
  roomId: z.string().trim().min(1, "roomId is required"),
});

export const SearchQuery = z.object({
  q: z
    .string()
    .trim()
    .min(2, "Search query must be at least 2 characters")
    .max(200, "Search query must be at most 200 characters"),
});

export const IndexRoomSchema = z.object({
  roomId: z.string().trim().min(1, "roomId is required"),
});
