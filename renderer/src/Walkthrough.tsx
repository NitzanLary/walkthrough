import React from "react";
import { Audio, AbsoluteFill, Sequence, staticFile, useVideoConfig } from "remotion";
import { Camera } from "./components/Camera";
import { Closing } from "./components/Closing";
import { CodePane } from "./components/CodePane";
import { LowerThird } from "./components/LowerThird";
import { Overview } from "./components/Overview";
import { Window } from "./components/Window";
import type { Walkthrough as WT } from "./lib/schema";
import { layoutWalkthrough, type FlatStep } from "./lib/steps";
import { dimFor, type CameraTarget } from "./lib/timeline";

// A step's narration has to be sounding by the time its lead is over.
// The player runs the timeline off the wall clock whether or not the clip has
// started, and once the clip is 0.65 s behind, it seeks the clip forward to
// catch up: the step opens partway into its first sentence. Three things
// keep the clip from falling that far behind.
//
// - The step is mounted PREMOUNT_S before its first frame, invisibly. A clip
//   is only requested once its step is mounted, so it is requested PREMOUNT_S
//   before its narration starts (after the step's lead), and takes about a
//   second to arrive over a network. The same margin keeps the cost of
//   building the step's code pane off the cut.
// - preload="auto". The player's audio elements default to "metadata", and
//   Chromium parks such an element once it has loaded; play() then takes about
//   half a second to produce sound.
// - pauseWhenBuffering holds the timeline while the clip still cannot play: a
//   jump to a step that was never premounted, or a slow link.
const PREMOUNT_S = 2;
// How long a part's title card stays up, in frames. LowerThird fades out by then.
const TITLE_CARD_FRAMES = 90;

const CodeStep: React.FC<{
  data: WT;
  step: FlatStep;
  prev: CameraTarget | null;
  target: CameraTarget;
}> = ({ data, step, prev, target }) => {
  const file = data.files.find((f) => f.path === step.file)!;
  return (
    <Window file={file}>
      <Camera prev={prev} target={target}>
        <CodePane
          file={file}
          focus={step.focus ?? null}
          dim={dimFor(step.action)}
          pulse={step.action === "highlight"}
        />
      </Camera>
    </Window>
  );
};

export const Walkthrough: React.FC<{ data: WT }> = ({ data }) => {
  const { fps } = useVideoConfig();
  if (!data) return <AbsoluteFill style={{ backgroundColor: "#1f1f1f" }} />;
  const { steps, targets, timeline, partStarts } = layoutWalkthrough(data, fps);
  const premountFor = Math.round(PREMOUNT_S * fps);

  return (
    <AbsoluteFill style={{ backgroundColor: "#181818" }}>
      {steps.map((st, i) => {
        const t = timeline[i];
        // Spring starts from the previous step's target only when it showed
        // the same file (scroll/highlight continuity); otherwise from top.
        const samePrevFile = i > 0 && steps[i - 1].file === st.file;
        const prev = samePrevFile ? targets[i - 1] : { y: 0, scale: 1 };
        return (
          <Sequence
            key={st.id}
            from={t.from}
            durationInFrames={t.durationInFrames}
            premountFor={premountFor}
          >
            {/* The narration waits out the step's lead, so the camera lands
                before anyone speaks. Premounted like the step itself, so the
                clip is still requested before the step is on screen. Not
                layout="none": Remotion ignores premountFor on such a Sequence. */}
            <Sequence from={t.lead} premountFor={premountFor}>
              {/* Remotion's HTML5 audio, not @remotion/media: the latter plays
                  through the Web Audio API, where playbackRate resamples the
                  buffer and takes the pitch up with it. An <audio> element
                  time-stretches instead — but only if asked, since Remotion
                  writes preservesPitch through verbatim and undefined is false. */}
              <Audio
                src={staticFile(st.audio.path)}
                preservePitch
                preload="auto"
                pauseWhenBuffering
              />
            </Sequence>
            {st.action === "overview" ? (
              <Overview data={data} />
            ) : st.action === "closing" ? (
              <Closing step={st} />
            ) : (
              <CodeStep data={data} step={st} prev={prev} target={targets[i]!} />
            )}
          </Sequence>
        );
      })}
      {/* One title card per part, in a Sequence of its own so that a short
          first step cannot cut it off. */}
      {data.parts.map((part, i) => (
        <Sequence
          key={part.id}
          from={timeline[partStarts[i]].from}
          durationInFrames={TITLE_CARD_FRAMES}
        >
          <LowerThird title={part.title} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
