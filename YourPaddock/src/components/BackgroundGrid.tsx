import React from 'react';
import { interpolate, useCurrentFrame } from 'remotion';
import { THEME } from '../theme';

interface Props {
  timecode?: string;
  category?: string;
}

export const BackgroundGrid: React.FC<Props> = ({
  timecode = 'LIVE // F1 2026',
  category = 'YOUR PADDOCK // INTELLIGENCE',
}) => {
  const frame = useCurrentFrame();

  // Subtle grid pulse
  const gridOpacity = interpolate(
    Math.sin(frame * 0.05),
    [-1, 1],
    [0.08, 0.14]
  );

  // Subtle scrolling telemetry horizontal scanline
  const scanlineY = (frame * 3) % 1080;

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        backgroundColor: THEME.colors.bg,
        overflow: 'hidden',
        fontFamily: THEME.typography.headline,
      }}
    >
      {/* Radial vignette */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(circle at 50% 30%, rgba(225, 6, 0, 0.06) 0%, rgba(11, 11, 13, 0.95) 75%)',
          pointerEvents: 'none',
        }}
      />

      {/* Grid Pattern */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          opacity: gridOpacity,
          backgroundImage: `
            linear-gradient(to right, rgba(255, 255, 255, 0.2) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(255, 255, 255, 0.2) 1px, transparent 1px)
          `,
          backgroundSize: '80px 80px',
        }}
      />

      {/* Subtle telemetry line */}
      <div
        style={{
          position: 'absolute',
          top: scanlineY,
          left: 0,
          right: 0,
          height: 1,
          background: 'linear-gradient(90deg, transparent 0%, rgba(225, 6, 0, 0.4) 50%, transparent 100%)',
          opacity: 0.6,
        }}
      />

      {/* Header telemetry metadata bar */}
      <div
        style={{
          position: 'absolute',
          top: 32,
          left: 64,
          right: 64,
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          fontFamily: THEME.typography.mono,
          fontSize: 13,
          letterSpacing: '0.15em',
          color: THEME.colors.textDim,
          textTransform: 'uppercase',
          zIndex: 50,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span
            style={{
              display: 'inline-block',
              width: 8,
              height: 8,
              borderRadius: '50%',
              backgroundColor: THEME.colors.red,
              boxShadow: `0 0 10px ${THEME.colors.red}`,
            }}
          />
          <span style={{ color: THEME.colors.textMuted }}>{category}</span>
        </div>
        <div>
          <span>{timecode}</span>
        </div>
      </div>

      {/* Footer copyright and attribution tag */}
      <div
        style={{
          position: 'absolute',
          bottom: 24,
          left: 64,
          right: 64,
          display: 'flex',
          justifyContent: 'space-between',
          fontFamily: THEME.typography.mono,
          fontSize: 11,
          color: THEME.colors.textDim,
          letterSpacing: '0.1em',
        }}
      >
        <span>CHANGE-AWARE F1 MONITORING · PERSISTENT PROVENANCE</span>
        <span>JOLPICA-F1 DATA · LOCAL GEMMA REASONING</span>
      </div>
    </div>
  );
};
