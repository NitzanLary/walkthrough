// @vitest-environment jsdom
import { Player, type PlayerRef } from "@remotion/player";
import { act, cleanup, render, waitFor } from "@testing-library/react";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Walkthrough } from "../Walkthrough";
import fixture from "../fixtures/walkthrough.json";
import type { Walkthrough as WT } from "../lib/schema";

// The fixture's first clip is 4000 ms: 120 frames at 30 fps plus the 15-frame
// tail, so chapter 2 starts on frame 135.
const CHAPTER_2_START = 135;
const inputProps = { data: fixture as unknown as WT };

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

describe("chapter narration", () => {
  it("is requested before its chapter starts, not on the chapter's first frame", () => {
    const { container, ref } = renderWalkthrough(CHAPTER_2_START - 16);
    step(ref); // half a second before chapter 2
    expect(requestedClips(container)).toEqual(["c01.mp3", "c02.mp3"]);
  });

  it("is loaded ready to play, not just far enough to know its length", () => {
    const { container, ref } = renderWalkthrough(CHAPTER_2_START - 16);
    step(ref);
    // The player's audio elements default to preload="metadata". Chromium parks
    // such an element once it has loaded, and play() then takes about half a
    // second to produce sound: as long as the drift the player tolerates.
    expect(clipElement(container, "c02.mp3").preload).toBe("auto");
  });

  it("holds the timeline until it can play, then lets it run", async () => {
    const { container, ref } = renderWalkthrough(0);
    step(ref);
    expect(requestedClips(container)).toEqual(["c01.mp3"]);

    act(() => ref.current!.play());
    await act(() => new Promise((r) => setTimeout(r, 400)));
    // Running ahead here is what makes the player seek the clip forward once it
    // does load, dropping the first words of the chapter.
    expect(ref.current!.getCurrentFrame()).toBe(1);

    const clip = clipElement(container, "c01.mp3");
    Object.defineProperty(clip, "readyState", { configurable: true, value: 4 });
    act(() => {
      clip.dispatchEvent(new Event("canplay"));
    });
    await waitFor(() => expect(ref.current!.getCurrentFrame()).toBeGreaterThan(1));
  });
});
