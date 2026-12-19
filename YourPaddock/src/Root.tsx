import React from 'react';
import { Composition, Still } from 'remotion';
import { YourPaddockDemoComposition } from './Composition';
import { THEME } from './theme';
import { Thumbnail } from './Thumbnail';

export const RemotionRoot: React.FC = () => {
  const totalFrames =
    THEME.timing.scene1Hook +
    THEME.timing.scene2Problem +
    THEME.timing.scene3Intro +
    THEME.timing.scene4Pulse +
    THEME.timing.scene5Ask +
    THEME.timing.scene6Race +
    THEME.timing.scene7Closing;

  return (
    <>
      <Composition
        id="YourPaddockDemo"
        component={YourPaddockDemoComposition}
        durationInFrames={totalFrames}
        fps={THEME.timing.fps}
        width={1920}
        height={1080}
      />
      <Still
        id="Thumbnail"
        component={Thumbnail}
        width={1920}
        height={1080}
      />
    </>
  );
};
