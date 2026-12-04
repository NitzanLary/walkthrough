// @vitest-environment jsdom
import { Player, type PlayerRef } from "@remotion/player";
import { act, cleanup, render, waitFor } from "@testing-library/react";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Walkthrough } from "../Walkthrough";
import fixture from "../fixtures/walkthrough.json";
import type { Walkthrough as WT } from "../lib/schema";
import { layoutWalkthrough } from "../lib/steps";
import { LEAD_MOVE } from "../lib/timeline";

const data = fixture as unknown as WT;
const [STEP_1, STEP_2] = layoutWalkthrough(data, 30).timeline;
// Step 2 (c02) zooms into a file, so its narration waits out a LEAD_MOVE.
const STEP_2_START = STEP_2.from;
const inputProps = { data };

function renderWalkthrough(initialFrame: number) {
  const ref = React.createRef<PlayerRef>();
  const utils = render(
    <Player
      ref={ref}
      component={Walkthrough}
      inputProps={inputProps}
      durationInFrames={900}
      fps={30}
      compositionWidth={1920}
      compositionHeight={1080}
      initialFrame={initialFrame}
      acknowledgeRemotionLicense
      logLevel="error" // jsdom has no AudioContext, which is a warning
    />,
  );
  return { ref, ...utils };
}

/**
 * Moves the playhead one frame on. The player hands a clip to an audio element
 * on the render after the one that mounted it, so a still frame shows nothing.
 */
function step(ref: React.RefObject<PlayerRef>) {
  act(() => ref.current!.seekTo(ref.current!.getCurrentFrame() + 1));
}

/** The clips the player has asked the browser for, by file name. */
function requestedClips(container: HTMLElement): string[] {
  return Array.from(container.querySelectorAll("audio"))
    .map((a) => a.src)
    .filter((src) => !src.startsWith("data:"))
    .map((src) => src.split("/").pop()!)
    .sort();
}

function clipElement(container: HTMLElement, file: string): HTMLAudioElement {
  return Array.from(container.querySelectorAll("audio")).find((a) => a.src.endsWith(file))!;
}

beforeEach(() => {
  // Remotion reads NODE_ENV=test as "rendering a video", where there is no
  // playback at all. These tests are about the player in a browser.
  vi.stubEnv("NODE_ENV", "development");
  // jsdom has the media element but none of its playback; nothing ever loads
  // unless a test says so, which is the slow network these tests are about.
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(async () => {});
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
});

describe("step narration", () => {
  it("is requested before its step starts, not on the step's first frame", () => {
    const { container, ref } = renderWalkthrough(STEP_2_START - 16);
    step(ref); // half a second before step 2
    expect(requestedClips(container)).toEqual(["c01.mp3", "c02.mp3"]);
  });

  it("is loaded ready to play, not just far enough to know its length", () => {
    const { container, ref } = renderWalkthrough(STEP_2_START - 16);
    step(ref);
    // The player's audio elements default to preload="metadata". Chromium parks
    // such an element once it has loaded, and play() then takes about half a
    // second to produce sound: as long as the drift the player tolerates.
    expect(clipElement(container, "c02.mp3").preload).toBe("auto");
  });

  it("holds the timeline until it can play, then lets it run", async () => {
    // Step 1's narration starts once its lead is over.
    const { container, ref } = renderWalkthrough(STEP_1.lead - 1);
    step(ref);
    expect(requestedClips(container)).toEqual(["c01.mp3"]);

    act(() => ref.current!.play());
    await act(() => new Promise((r) => setTimeout(r, 400)));
    // Running ahead here is what makes the player seek the clip forward once it
    // does load, dropping the first words of the step.
    expect(ref.current!.getCurrentFrame()).toBe(STEP_1.lead);

    const clip = clipElement(container, "c01.mp3");
    Object.defineProperty(clip, "readyState", { configurable: true, value: 4 });
    act(() => {
      clip.dispatchEvent(new Event("canplay"));
    });
    await waitFor(() => expect(ref.current!.getCurrentFrame()).toBeGreaterThan(STEP_1.lead));
  });

  it("plays after the step's lead", () => {
    expect(STEP_2.lead).toBe(LEAD_MOVE);
    const play = vi.mocked(HTMLMediaElement.prototype.play);
    const playedClips = () =>
      play.mock.contexts.map((el) => (el as HTMLAudioElement).src.split("/").pop());

    // The clip has loaded either way: whether it plays is down to the frame.
    const playFrom = (frame: number) => {
      const { container, ref } = renderWalkthrough(frame - 1);
      step(ref);
      const clip = clipElement(container, "c02.mp3");
      Object.defineProperty(clip, "readyState", { configurable: true, value: 4 });
      act(() => {
        clip.dispatchEvent(new Event("canplay"));
      });
      act(() => ref.current!.play());
    };

    // The camera is still moving on the step's first frame: no speech yet.
    playFrom(STEP_2_START);
    expect(playedClips()).not.toContain("c02.mp3");
    cleanup();
    play.mockClear();

    // Once the camera has landed, the narration starts.
    playFrom(STEP_2_START + LEAD_MOVE);
    expect(playedClips()).toContain("c02.mp3");
  });
});
