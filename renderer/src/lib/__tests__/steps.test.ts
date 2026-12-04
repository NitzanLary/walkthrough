import { describe, expect, it } from "vitest";
import fixture from "../../fixtures/walkthrough.json";
import { WalkthroughSchema } from "../schema";
import { flattenSteps, layoutWalkthrough } from "../steps";

const data = WalkthroughSchema.parse(fixture);

describe("flattenSteps", () => {
  it("lists every step of every part in order", () => {
    const steps = flattenSteps(data);
    expect(steps).toHaveLength(7);
    expect(steps.map((s) => s.id)).toEqual(["c01", "c02", "c03", "c04", "c04b", "c05", "c06"]);
  });

  it("tags each step with its part", () => {
    const steps = flattenSteps(data);
    expect(steps.map((s) => s.firstInPart)).toEqual([true, true, false, true, false, true, true]);
    expect(steps.map((s) => s.lastInPart)).toEqual([true, false, true, false, true, true, true]);
    expect(steps.map((s) => s.partIndex)).toEqual([0, 1, 1, 2, 2, 3, 4]);
    expect(steps[2].partTitle).toBe("A bucket of tokens");
  });
});

describe("layoutWalkthrough", () => {
  it("indexes the first step of each part", () => {
    expect(layoutWalkthrough(data, 30).partStarts).toEqual([0, 1, 3, 5, 6]);
  });

  it("gives every step a target and a timing", () => {
    const { steps, targets, timeline } = layoutWalkthrough(data, 30);
    expect(targets).toHaveLength(steps.length);
    expect(timeline.map((t) => t.id)).toEqual(steps.map((s) => s.id));
  });
});
