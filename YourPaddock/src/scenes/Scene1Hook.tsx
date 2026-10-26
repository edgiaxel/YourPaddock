import React from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { BackgroundGrid } from '../components/BackgroundGrid';
import { THEME } from '../theme';

export const Scene1Hook: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // News ticker streaming items in background
  const headlines = [
    { tag: 'AUSTIN GP', text: 'VERSTAPPEN BAFFLED AFTER MISSING OUT ON POLE', time: '17:24' },
    { tag: 'MERCEDES', text: 'ANTONELLI TAKES POLE IN AUSTIN, RUSSELL SIXTH', time: '17:39' },
    { tag: 'RED BULL', text: 'LOSS OF PACE IN Q3 SOMETHING WE HAVE TO LOOK AT', time: '17:24' },
    { tag: 'TECHNICAL', text: 'WHAT ARE THE TYRE STRATEGY OPTIONS FOR US GP?', time: '16:45' },
    { tag: 'FIA DOC', text: 'STEWARDS DECISION - CAR 12 GRID PENALTY', time: '15:12' },
    { tag: 'TIMING', text: 'SECTOR 1 DELTA -0.142s // TRACK TEMP 34.2°C', time: '14:58' },
  ];

  // Camera scale in
  const camScale = interpolate(frame, [0, 180], [0.96, 1.04], { extrapolateRight: 'clamp' });

  // Kinetic typography springs
  const line1Progress = spring({ frame: frame - 15, fps, config: { damping: 14, mass: 0.8 } });
  const line2Progress = spring({ frame: frame - 45, fps, config: { damping: 14, mass: 0.8 } });
  const subProgress = spring({ frame: frame - 80, fps, config: { damping: 14, mass: 0.8 } });

  // Red accent line wipe
  const lineWipe = interpolate(frame, [45, 95], [0, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        position: 'relative',
        width: 1920,
        height: 1080,
        backgroundColor: THEME.colors.bg,
        overflow: 'hidden',
        transform: `scale(${camScale})`,
        transformOrigin: 'center center',
      }}
    >
      <BackgroundGrid timecode="SCENE 01 // SIGNAL HOOK" category="2026 FORMULA 1 WORLD CHAMPIONSHIP" />

      {/* Floating editorial headline ticker layer (angled motorsport perspective) */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          gap: 28,
          opacity: 0.22,
          transform: 'rotate(-4deg) scale(1.15)',
          transformOrigin: 'center center',
          pointerEvents: 'none',
        }}
      >
        {headlines.map((item, idx) => {
          const xOffset = ((frame * (1.2 + idx * 0.3) * (idx % 2 === 0 ? 1 : -1)) % 1200) - 400;
          return (
            <div
              key={idx}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 20,
                transform: `translateX(${xOffset}px)`,
                fontFamily: THEME.typography.mono,
                fontSize: 22,
                letterSpacing: '0.12em',
                whiteSpace: 'nowrap',
                color: idx === 1 ? THEME.colors.red : THEME.colors.textMuted,
              }}
            >
              <span
                style={{
                  padding: '2px 8px',
                  borderRadius: 4,
                  backgroundColor: 'rgba(255, 255, 255, 0.08)',
                  fontSize: 16,
                  color: THEME.colors.textPrimary,
                }}
              >
                {item.tag}
              </span>
              <span>{item.text}</span>
              <span style={{ color: THEME.colors.textDim }}>[{item.time}]</span>
              <span style={{ color: THEME.colors.borderLight }}>///</span>
            </div>
          );
        })}
      </div>

      {/* Vignette mask over ticker */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: 'radial-gradient(ellipse at center, rgba(11, 11, 13, 0.85) 0%, rgba(11, 11, 13, 0.98) 85%)',
        }}
      />

      {/* Center Cinematic Statement */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '0 120px',
          textAlign: 'center',
          zIndex: 10,
        }}
      >
        {/* Sub-badge */}
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 10,
            padding: '6px 16px',
            borderRadius: 9999,
            backgroundColor: 'rgba(225, 6, 0, 0.12)',
            border: `1px solid rgba(225, 6, 0, 0.35)`,
            marginBottom: 32,
            opacity: line1Progress,
            transform: `translateY(${(1 - line1Progress) * 20}px)`,
          }}
        >
          <span style={{ width: 6, height: 6, borderRadius: '50%', backgroundColor: THEME.colors.red }} />
          <span
            style={{
              fontFamily: THEME.typography.mono,
              fontSize: 13,
              fontWeight: 600,
              letterSpacing: '0.2em',
              color: THEME.colors.textPrimary,
              textTransform: 'uppercase',
            }}
          >
            The Motorsport Intelligence Problem
          </span>
        </div>

        {/* Headline 1 */}
        <div
          style={{
            fontFamily: THEME.typography.headline,
            fontWeight: 800,
            fontSize: 64,
            lineHeight: 1.15,
            letterSpacing: '-0.03em',
            color: THEME.colors.textPrimary,
            opacity: line1Progress,
            transform: `translateY(${(1 - line1Progress) * 30}px)`,
          }}
        >
          F1 generates <span style={{ color: THEME.colors.red }}>thousands</span> of stories.
        </div>

        {/* Headline 2 */}
        <div
          style={{
            fontFamily: THEME.typography.headline,
            fontWeight: 800,
            fontSize: 64,
            lineHeight: 1.15,
            letterSpacing: '-0.03em',
            color: THEME.colors.textSecondary,
            marginTop: 16,
            opacity: line2Progress,
            transform: `translateY(${(1 - line2Progress) * 30}px)`,
            position: 'relative',
          }}
        >
          Keeping track of them is another race.
          {/* Animated red underline */}
          <div
            style={{
              position: 'absolute',
              bottom: -12,
              left: '10%',
              width: `${lineWipe * 0.8}%`,
              height: 4,
              backgroundColor: THEME.colors.red,
              borderRadius: 2,
              boxShadow: `0 0 16px ${THEME.colors.red}`,
            }}
          />
        </div>

        {/* Supporting statement */}
        <p
          style={{
            fontFamily: THEME.typography.headline,
            fontSize: 24,
            fontWeight: 400,
            color: THEME.colors.textMuted,
            maxWidth: 780,
            marginTop: 48,
            lineHeight: 1.5,
            opacity: subProgress,
            transform: `translateY(${(1 - subProgress) * 20}px)`,
          }}
        >
          Fragmented outlets. Contradictory reports. Lost technical context.
        </p>
      </div>
    </div>
  );
};
