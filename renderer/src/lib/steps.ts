import type { Step, Walkthrough } from "./schema";
import { buildTimeline, stepTargets, type CameraTarget, type StepTiming } from "./timeline";

export type FlatStep = Step & {
  partIndex: number;
  partTitle: string;
  firstInPart: boolean;
  lastInPart: boolean;
};

/** Every step of every part, in order, tagged with the part it belongs to. */
export function flattenSteps(data: Walkthrough): FlatStep[] {
  return data.parts.flatMap((part, partIndex) =>
    part.steps.map((step, i) => ({
      ...step,
      partIndex,
      partTitle: part.title,
      firstInPart: i === 0,
      lastInPart: i === part.steps.length - 1,
    })),
  );
}

export type Layout = {
  steps: FlatStep[];
  targets: (CameraTarget | null)[];
  timeline: StepTiming[];
  /** Index in `steps` of each part's first step. */
  partStarts: number[];
};

export function layoutWalkthrough(data: Walkthrough, fps: number): Layout {
  const steps = flattenSteps(data);
  const targets = stepTargets(data, steps);
  const timeline = buildTimeline(steps, targets, fps);
  const partStarts = steps.flatMap((s, i) => (s.firstInPart ? [i] : []));
  return { steps, targets, timeline, partStarts };
}
