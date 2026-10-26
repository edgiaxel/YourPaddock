import React from 'react';
import { Audio, Series, staticFile } from 'remotion';
import { Scene1Hook } from './scenes/Scene1Hook';
import { Scene2Problem } from './scenes/Scene2Problem';
import { Scene3Intro } from './scenes/Scene3Intro';
import { Scene4PaddockPulse } from './scenes/Scene4PaddockPulse';
import { Scene5AskPaddock } from './scenes/Scene5AskPaddock';
import { Scene6RaceIntel } from './scenes/Scene6RaceIntel';
import { Scene7Closing } from './scenes/Scene7Closing';
import { THEME } from './theme';

export const YourPaddockDemoComposition: React.FC = () => {
  return (
    <div style={{ position: 'relative', width: 1920, height: 1080, backgroundColor: THEME.colors.bg }}>
      {/* Background Cinematic Soundtrack */}
      <Audio src={staticFile('soundtrack.wav')} volume={0.85} />

      {/* Frame-accurate Scene Sequence */}
      <Series>
        {/* Scene 1: The Hook (0–6s) */}
        <Series.Sequence durationInFrames={THEME.timing.scene1Hook}>
          <Scene1Hook />
        </Series.Sequence>

        {/* Scene 2: The Problem (6–15s) */}
        <Series.Sequence durationInFrames={THEME.timing.scene2Problem}>
          <Scene2Problem />
        </Series.Sequence>

        {/* Scene 3: Introducing Your Paddock & Pipeline (15–28s) */}
        <Series.Sequence durationInFrames={THEME.timing.scene3Intro}>
          <Scene3Intro />
        </Series.Sequence>

        {/* Scene 4: Paddock Pulse (28–42s) */}
        <Series.Sequence durationInFrames={THEME.timing.scene4Pulse}>
          <Scene4PaddockPulse />
        </Series.Sequence>

        {/* Scene 5: Ask Paddock (42–56s) */}
        <Series.Sequence durationInFrames={THEME.timing.scene5Ask}>
          <Scene5AskPaddock />
        </Series.Sequence>

        {/* Scene 6: Race Intelligence & Trends (56–68s) */}
        <Series.Sequence durationInFrames={THEME.timing.scene6Race}>
          <Scene6RaceIntel />
        </Series.Sequence>

        {/* Scene 7: Closing & Product Reveal (68–75s) */}
        <Series.Sequence durationInFrames={THEME.timing.scene7Closing}>
          <Scene7Closing />
        </Series.Sequence>
      </Series>
    </div>
  );
};
