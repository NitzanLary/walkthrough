import { describe, expect, it } from "vitest";
import { MAX_CUE_CHARS, buildCues, cueAt, splitNarration } from "../captions";
import { LEAD_MOVE, buildTimeline } from "../timeline";
import type { FlatStep } from "../steps";

// Each step shows a file with no camera target, so each opens on a LEAD_MOVE.
const step = (id: string, narration: string, duration_ms: number) =>
  ({
    id, action: "show", file: "f.py", narration,
    audio: { path: `audio/${id}.mp3`, duration_ms }, lastInPart: true,
  }) as unknown as FlatStep;
const timelineFor = (steps: FlatStep[]) => buildTimeline(steps, steps.map(() => null), 30);

describe("splitNarration", () => {
  it("splits on sentence boundaries and keeps the terminator", () => {
    expect(splitNarration("One thing. Then another! Why? ")).toEqual([
      "One thing.",
      "Then another!",
      "Why?",
    ]);
  });

  it("wraps a sentence too long for one cue at word boundaries", () => {
    const long = `${"word ".repeat(40).trim()}.`;
    const cues = splitNarration(long);
    expect(cues.length).toBeGreaterThan(1);
    for (const c of cues) expect(c.length).toBeLessThanOrEqual(MAX_CUE_CHARS);
    expect(cues.join(" ")).toBe(long);
  });

  it("has nothing to say about empty narration", () => {
    expect(splitNarration("   ")).toEqual([]);
  });
});

describe("buildCues", () => {
  const steps = [
    step("c1", "First sentence. Second one here.", 4000),
    step("c2", "Only one.", 2000),
  ];
  const timeline = timelineFor(steps);
  const cues = buildCues(steps, timeline, 30);

  it("tiles each step's audio with no gap and no overlap", () => {
    const first = cues.filter((c) => c.stepIndex === 0);
    const t = timeline[0];
    expect(first).toHaveLength(2);
    expect(first[0].from).toBe(t.from + t.lead);
    expect(first[1].from).toBe(first[0].from + first[0].durationInFrames);
    const end = first[1].from + first[1].durationInFrames;
    expect(end).toBe(t.from + t.lead + 120); // 4000ms at 30fps
  });

  it("stops before the step's trailing silence", () => {
    const last = cues[cues.length - 1];
    const t = timeline[1];
    expect(last.from + last.durationInFrames).toBeLessThan(t.from + t.durationInFrames);
  });

  it("longer text gets the longer slot", () => {
    const [a, b] = cues;
    expect(b.text.length).toBeGreaterThan(a.text.length);
    expect(b.durationInFrames).toBeGreaterThan(a.durationInFrames);
  });
});

describe("cueAt", () => {
  const steps = [step("c1", "First sentence. Second one here.", 4000)];
  const [t] = timelineFor(steps);
  const cues = buildCues(steps, [t], 30);
  const start = t.from + t.lead;

  it("returns the cue covering the frame", () => {
    expect(cueAt(cues, start)?.text).toBe("First sentence.");
    expect(cueAt(cues, start + 119)?.text).toBe("Second one here.");
  });

  it("returns null once the narration is over", () => {
    expect(cueAt(cues, start + 120)).toBeNull();
  });

  it("no cue covers a frame inside the step's lead", () => {
    expect(t.lead).toBe(LEAD_MOVE);
    expect(cueAt(cues, t.from + t.lead - 1)).toBeNull();
    expect(cueAt(cues, t.from + t.lead)).toBe(cues[0]);
  });
});
