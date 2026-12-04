// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import axe from "axe-core";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// The Remotion player needs a canvas and audio; the shell around it is what
// these tests are about, so it is replaced by a ref-compatible stub.
const player = vi.hoisted(() => ({
  seekTo: vi.fn(),
  toggle: vi.fn(),
  play: vi.fn(),
  pause: vi.fn(),
  mute: vi.fn(),
  unmute: vi.fn(),
  isMuted: vi.fn(() => false),
  isPlaying: vi.fn(() => false),
  getCurrentFrame: vi.fn(() => 0),
  requestFullscreen: vi.fn(),
  addEventListener: vi.fn(),
  removeEventListener: vi.fn(),
}));

// Every set of props the shell has handed <Player>, so a test can check that
// they keep their identity across re-renders.
const playerProps = vi.hoisted(() => [] as Record<string, unknown>[]);

vi.mock("@remotion/player", async () => {
  const react = await import("react");
  return {
    Player: react.forwardRef((props: Record<string, unknown>, ref) => {
      playerProps.push(props);
      react.useImperativeHandle(ref, () => player);
      return react.createElement("div", { "data-testid": "stage" });
    }),
  };
});

import fixture from "../fixtures/walkthrough.json";
import { PlayerPage } from "../Player";
import { FPS } from "../Root";
import { WalkthroughSchema } from "../lib/schema";
import { layoutWalkthrough } from "../lib/steps";

const { steps, timeline, partStarts } = layoutWalkthrough(
  WalkthroughSchema.parse(fixture),
  FPS,
);
const partFrom = (i: number) => timeline[partStarts[i]].from;

beforeEach(() => {
  vi.clearAllMocks();
  playerProps.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({ json: async () => fixture })),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function renderPlayer() {
  const utils = render(<PlayerPage />);
  await screen.findByRole("navigation", { name: "Parts" });
  return utils;
}

describe("player shell accessibility", () => {
  it("has no automatically detectable accessibility violations", async () => {
    const { container } = await renderPlayer();
    const results = await axe.run(container, {
      runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
      // The test mounts the shell into a bare container rather than a document,
      // so landmark-completeness rules have nothing to judge.
      rules: { region: { enabled: false } },
    });
    expect(results.violations.map((v) => `${v.id}: ${v.nodes.length}`)).toEqual([]);
  });

  it("announces loading and load failures", async () => {
    render(<PlayerPage />);
    expect(screen.getByRole("status").textContent).toContain("Loading");
    cleanup();
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new Error("boom"))));
    render(<PlayerPage />);
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("boom"));
  });
});

describe("part navigation without a mouse", () => {
  it("renders parts as buttons in a list and marks the current one", async () => {
    await renderPlayer();
    const nav = screen.getByRole("navigation", { name: "Parts" });
    const buttons = within(nav).getAllByRole("button");
    expect(buttons).toHaveLength(fixture.parts.length);
    expect(buttons[0].getAttribute("aria-current")).toBe("true");
    expect(buttons[1].getAttribute("aria-current")).toBeNull();
  });

  it("every part button is reachable by tab and seeks when activated", async () => {
    await renderPlayer();
    const nav = screen.getByRole("navigation", { name: "Parts" });
    const third = within(nav).getAllByRole("button")[2];
    third.focus();
    expect(document.activeElement).toBe(third);
    fireEvent.click(third); // what Enter and Space do to a native button
    expect(player.seekTo).toHaveBeenCalledWith(partFrom(2));
  });
});

describe("keyboard shortcuts", () => {
  const press = (key: string) =>
    fireEvent.keyDown(screen.getByTestId("stage"), { key });

  it("plays, seeks, and moves between parts from the keyboard", async () => {
    await renderPlayer();
    press("k");
    expect(player.toggle).toHaveBeenCalledTimes(1);

    press("ArrowRight");
    expect(player.seekTo).toHaveBeenLastCalledWith(5 * FPS);
    press("l");
    expect(player.seekTo).toHaveBeenLastCalledWith(10 * FPS);
    press("ArrowLeft");
    expect(player.seekTo).toHaveBeenLastCalledWith(0); // clamped at the start

    press("n");
    expect(player.seekTo).toHaveBeenLastCalledWith(partFrom(1));
    press("End");
    expect(player.seekTo).toHaveBeenLastCalledWith(partFrom(fixture.parts.length - 1));
    press("Home");
    expect(player.seekTo).toHaveBeenLastCalledWith(0);
    press("n");
    press("p");
    expect(player.seekTo).toHaveBeenLastCalledWith(0);
  });

  it("next part from the last part stays on the last part", async () => {
    await renderPlayer();
    press("End");
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Part 5 of 5: Closing"));
    press("n");
    expect(player.seekTo).toHaveBeenLastCalledWith(partFrom(4));
    expect(screen.getByRole("status").textContent).toContain("Part 5 of 5");
  });

  it("changes speed and toggles captions and mute", async () => {
    await renderPlayer();
    const speed = screen.getByLabelText(/speed/i) as HTMLSelectElement;
    expect(speed.value).toBe("1");
    press(".");
    expect(speed.value).toBe("1.25");
    press(",");
    expect(speed.value).toBe("1");

    const captions = screen.getByRole("button", { name: "Captions" });
    expect(captions.getAttribute("aria-pressed")).toBe("true");
    press("c");
    expect(captions.getAttribute("aria-pressed")).toBe("false");

    press("m");
    expect(player.mute).toHaveBeenCalledTimes(1);
  });

  it("leaves space to the control that has focus", async () => {
    await renderPlayer();
    const play = screen.getByRole("button", { name: "Play" });
    fireEvent.keyDown(play, { key: " " });
    expect(player.toggle).not.toHaveBeenCalled();
  });
});

describe("captions and transcript", () => {
  it("shows no caption during the first step's lead, then its first sentence", async () => {
    await renderPlayer();
    const captions = screen.getByRole("region", { name: "Captions" });
    expect(captions.textContent).toBe("");

    const onFrame = player.addEventListener.mock.calls.find(
      ([event]) => event === "frameupdate",
    )![1] as (e: { detail: { frame: number } }) => void;
    await act(async () => onFrame({ detail: { frame: timeline[0].from + timeline[0].lead } }));
    const first = fixture.parts[0].steps[0].narration.match(/[^.!?]+[.!?]*/)![0].trim();
    expect(captions.textContent).toContain(first);
  });

  it("carries the narration of every step in the transcript", async () => {
    await renderPlayer();
    const transcript = screen.getByRole("region", { name: "Transcript" });
    for (const step of steps) {
      expect(transcript.textContent).toContain(step.narration);
    }
    expect(within(transcript).getAllByRole("button")).toHaveLength(fixture.parts.length);
  });
});

describe("props handed to the player", () => {
  // The shell re-renders on every frame to move the caption and the current
  // part. A fresh object identity on either of these props tears down the
  // player's media pipeline and starts a new one while the old one is still
  // playing, so the narration stacks up a few milliseconds behind itself.
  it("keeps inputProps and style identical when the frame advances", async () => {
    await renderPlayer();
    const before = playerProps.length;
    expect(before).toBeGreaterThan(0);

    const onFrame = player.addEventListener.mock.calls.find(
      ([event]) => event === "frameupdate",
    )![1] as (e: { detail: { frame: number } }) => void;
    await act(async () => onFrame({ detail: { frame: 42 } }));

    expect(playerProps.length).toBeGreaterThan(before); // it really did re-render
    expect(playerProps[playerProps.length - 1].inputProps).toBe(
      playerProps[before - 1].inputProps,
    );
    expect(playerProps[playerProps.length - 1].style).toBe(
      playerProps[before - 1].style,
    );
  });
});

describe("fullscreen", () => {
  // jsdom has no fullscreen API at all, so the element the shell asks to
  // expand is captured off `this`.
  let target: HTMLElement | null = null;
  const requestFullscreen = vi.fn(function (this: HTMLElement) {
    target = this;
    return Promise.resolve();
  });

  beforeEach(() => {
    target = null;
    Element.prototype.requestFullscreen = requestFullscreen;
  });
  afterEach(() => {
    delete (Element.prototype as Partial<Element>).requestFullscreen;
  });

  // Fullscreening the <Player> element alone leaves the viewer with no way to
  // pause, seek or read a caption: the built-in controls are switched off, so
  // every control lives in the shell around it.
  it("expands an element that still contains the controls and captions", async () => {
    await renderPlayer();
    fireEvent.click(screen.getByRole("button", { name: "Fullscreen" }));

    expect(requestFullscreen).toHaveBeenCalledTimes(1);
    expect(player.requestFullscreen).not.toHaveBeenCalled();
    expect(target).not.toBeNull();
    for (const name of ["Play", "Previous part", "Next part", "Captions", "Mute"]) {
      expect(target!.contains(screen.getByRole("button", { name }))).toBe(true);
    }
    expect(target!.contains(screen.getByRole("slider", { name: "Seek" }))).toBe(true);
    expect(target!.contains(screen.getByRole("region", { name: "Captions" }))).toBe(true);
    expect(target!.contains(screen.getByRole("status"))).toBe(true);
  });
});
