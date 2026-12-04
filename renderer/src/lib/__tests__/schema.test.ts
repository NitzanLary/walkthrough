import { describe, expect, it } from "vitest";
import fixture from "../../fixtures/walkthrough.json";
import { WalkthroughSchema } from "../schema";

describe("WalkthroughSchema", () => {
  it("accepts the committed fixture", () => {
    expect(() => WalkthroughSchema.parse(fixture)).not.toThrow();
  });

  it("rejects a v1 file", () => {
    const bad = structuredClone(fixture) as never as typeof fixture;
    (bad as { version: unknown }).version = 1;
    expect(() => WalkthroughSchema.parse(bad)).toThrow();
  });

  it("rejects a part with no steps", () => {
    const bad = structuredClone(fixture) as never as typeof fixture;
    bad.parts[1].steps = [];
    expect(() => WalkthroughSchema.parse(bad)).toThrow();
  });

  it("rejects a code step without focus", () => {
    const bad = structuredClone(fixture) as never as typeof fixture;
    (bad.parts[1].steps[0] as { focus: unknown }).focus = null;
    expect(() => WalkthroughSchema.parse(bad)).toThrow(/require file and focus/);
  });

  it("rejects an overview step carrying a file", () => {
    const bad = structuredClone(fixture) as never as typeof fixture;
    (bad.parts[0].steps[0] as { file: unknown }).file = "api/app.py";
    expect(() => WalkthroughSchema.parse(bad)).toThrow(/carry no file\/focus/);
  });
});
