import { z } from "zod";

export const FocusSchema = z.object({
  start: z.number().int().min(1),
  end: z.number().int().min(1),
  anchor: z.string(),
});

export const FileSchema = z.object({
  path: z.string(),
  language: z.string().nullish(),
  status: z.enum(["added", "modified", "deleted", "renamed"]),
  old_path: z.string().nullish(),
  before: z.string(),
  after: z.string(),
});

export const AudioSchema = z.object({
  path: z.string(),
  duration_ms: z.number().int().positive(),
});

export const StepSchema = z
  .object({
    id: z.string(),
    action: z.enum(["overview", "show", "scroll", "zoom", "highlight", "closing"]),
    file: z.string().nullish(),
    focus: FocusSchema.nullish(),
    narration: z.string(),
    audio: AudioSchema,
  })
  .superRefine((st, ctx) => {
    const bookend = st.action === "overview" || st.action === "closing";
    if (bookend && (st.file != null || st.focus != null)) {
      ctx.addIssue({ code: "custom", message: `${st.id}: ${st.action} steps carry no file/focus` });
    }
    if (!bookend && (st.file == null || st.focus == null)) {
      ctx.addIssue({ code: "custom", message: `${st.id}: ${st.action} steps require file and focus` });
    }
  });

export const PartSchema = z.object({
  id: z.string(),
  title: z.string(),
  steps: z.array(StepSchema).min(1),
});

export const WalkthroughSchema = z.object({
  version: z.literal(2),
  meta: z.object({
    repo: z.string(),
    base: z.string(),
    head: z.string(),
    base_sha: z.string(),
    head_sha: z.string(),
    title: z.string(),
    summary: z.string(),
    stats: z.object({ files: z.number(), added: z.number(), removed: z.number() }),
    skipped: z.array(z.string()),
    generated_at: z.string(),
  }),
  files: z.array(FileSchema),
  parts: z.array(PartSchema),
});

export type Walkthrough = z.infer<typeof WalkthroughSchema>;
export type Step = z.infer<typeof StepSchema>;
export type Part = z.infer<typeof PartSchema>;
export type FileEntry = z.infer<typeof FileSchema>;
export type Focus = z.infer<typeof FocusSchema>;
export type AudioRef = z.infer<typeof AudioSchema>;
export type Action = Step["action"];
