import React from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { BackgroundGrid } from '../components/BackgroundGrid';
import { BrowserFrame } from '../components/BrowserFrame';
import { THEME } from '../theme';

export const Scene4PaddockPulse: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Smooth vertical panning across the real briefing card
  // Frame 0-140: Focus on Headline & Antonelli Pole (Development 1)
  // Frame 140-280: Focus on Verstappen strong start (Development 2) & Why it matters
  // Frame 280-420: Focus on Still Open questions & Watch list

  const cropY = interpolate(frame, [0, 140, 280, 420], [-130, -220, -340, -420], {
    extrapolateRight: 'clamp',
  });

  // Callout animation springs
  const callout1Progress = spring({
    frame: frame - 20,
    fps,
    config: { damping: 14, mass: 0.7 },
  });
  const callout2Progress = spring({
    frame: frame - 150,
    fps,
    config: { damping: 14, mass: 0.7 },
  });
  const callout3Progress = spring({
    frame: frame - 270,
    fps,
    config: { damping: 14, mass: 0.7 },
  });

  return (
    <div
      style={{
        position: 'relative',
        width: 1920,
        height: 1080,
        backgroundColor: THEME.colors.bg,
        overflow: 'hidden',
      }}
    >
      <BackgroundGrid timecode="SCENE 04 // PADDOCK PULSE" category="AUTOMATIC EDITORIAL BRIEFING" />

      {/* Main Split Layout */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '80px 90px 60px 90px',
          gap: 50,
        }}
      >
        {/* Left: Browser Window with fully visible text */}
        <div style={{ flex: '0 0 1020px', height: 780, position: 'relative' }}>
          <BrowserFrame url="https://your-paddock-web.onrender.com/overview" width="100%" height="100%">
            <div
              style={{
                width: '100%',
                height: '100%',
                overflow: 'hidden',
                position: 'relative',
                backgroundColor: '#0B0B0D',
              }}
            >
              {/* Screenshot container with calibrated crop and zero horizontal clipping */}
              <div
                style={{
                  width: '100%',
                  transform: `translateY(${cropY}px)`,
                  transition: 'none',
                }}
              >
                <Img
                  src={staticFile('screenshots/01-overview.png')}
                  style={{
                    width: '100%',
                    height: 'auto',
                    display: 'block',
                  }}
                />
              </div>

              {/* Highlighting Spotlight Box (synchronized with the current phase) */}
              {frame >= 20 && frame < 150 && (
                <div
                  style={{
                    position: 'absolute',
                    top: 155,
                    left: 20,
                    right: 20,
                    height: 195,
                    border: `2px solid ${THEME.colors.red}`,
                    borderRadius: 10,
                    boxShadow: '0 0 24px rgba(225, 6, 0, 0.35), inset 0 0 16px rgba(225, 6, 0, 0.08)',
                    pointerEvents: 'none',
                  }}
                />
              )}
              {frame >= 150 && frame < 270 && (
                <div
                  style={{
                    position: 'absolute',
                    top: 155,
                    left: 20,
                    right: 20,
                    height: 215,
                    border: `2px solid ${THEME.colors.blue}`,
                    borderRadius: 10,
                    boxShadow: '0 0 24px rgba(59, 130, 246, 0.35), inset 0 0 16px rgba(59, 130, 246, 0.08)',
                    pointerEvents: 'none',
                  }}
                />
              )}
              {frame >= 270 && (
                <div
                  style={{
                    position: 'absolute',
                    top: 170,
                    left: 20,
                    right: 20,
                    height: 175,
                    border: `2px solid ${THEME.colors.amber}`,
                    borderRadius: 10,
                    boxShadow: '0 0 24px rgba(245, 158, 11, 0.35), inset 0 0 16px rgba(245, 158, 11, 0.08)',
                    pointerEvents: 'none',
                  }}
                />
              )}
            </div>
          </BrowserFrame>
        </div>

        {/* Right: Technical Highlights */}
        <div
          style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            gap: 22,
            justifyContent: 'center',
          }}
        >
          <div>
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 8,
                padding: '4px 12px',
                borderRadius: 9999,
                backgroundColor: 'rgba(225, 6, 0, 0.15)',
                border: '1px solid rgba(225, 6, 0, 0.4)',
                fontFamily: THEME.typography.mono,
                fontSize: 12,
                color: THEME.colors.red,
                fontWeight: 700,
                textTransform: 'uppercase',
                marginBottom: 12,
              }}
            >
              ★ CORE FEATURE
            </div>
            <h2
              style={{
                fontFamily: THEME.typography.headline,
                fontSize: 38,
                fontWeight: 800,
                color: THEME.colors.textPrimary,
                margin: 0,
                letterSpacing: '-0.02em',
              }}
            >
              Paddock Pulse
            </h2>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 16, color: THEME.colors.textMuted, marginTop: 8 }}>
              Change-aware editorial briefing created automatically upon fresh ingestion.
            </p>
          </div>

          {/* Callout 1 */}
          <div
            style={{
              padding: 20,
              borderRadius: 12,
              backgroundColor: THEME.colors.bgCard,
              border: `1px solid ${frame < 150 ? THEME.colors.red : THEME.colors.border}`,
              opacity: callout1Progress,
              transform: `translateX(${(1 - callout1Progress) * 30}px)`,
              transition: 'border 0.3s ease',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <span style={{ color: THEME.colors.red, fontWeight: 700 }}>01</span>
              <span style={{ fontFamily: THEME.typography.mono, fontSize: 13, fontWeight: 700, color: THEME.colors.textPrimary }}>
                REPORTED VS CONTEXTUAL INFERENCE
              </span>
            </div>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 14, color: THEME.colors.textMuted, margin: 0, lineHeight: 1.4 }}>
              Direct facts (“Antonelli pole 1m34.035s”) are clearly segregated from labeled inferences (“Why it might matter”).
            </p>
          </div>

          {/* Callout 2 */}
          <div
            style={{
              padding: 20,
              borderRadius: 12,
              backgroundColor: THEME.colors.bgCard,
              border: `1px solid ${frame >= 150 && frame < 270 ? THEME.colors.blue : THEME.colors.border}`,
              opacity: callout2Progress,
              transform: `translateX(${(1 - callout2Progress) * 30}px)`,
              transition: 'border 0.3s ease',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <span style={{ color: THEME.colors.blue, fontWeight: 700 }}>02</span>
              <span style={{ fontFamily: THEME.typography.mono, fontSize: 13, fontWeight: 700, color: THEME.colors.textPrimary }}>
                HONEST UNRESOLVED QUESTIONS
              </span>
            </div>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 14, color: THEME.colors.textMuted, margin: 0, lineHeight: 1.4 }}>
              Explicitly notes what available evidence cannot establish. No fake certainty or hallucinations.
            </p>
          </div>

          {/* Callout 3 */}
          <div
            style={{
              padding: 20,
              borderRadius: 12,
              backgroundColor: THEME.colors.bgCard,
              border: `1px solid ${frame >= 270 ? THEME.colors.amber : THEME.colors.border}`,
              opacity: callout3Progress,
              transform: `translateX(${(1 - callout3Progress) * 30}px)`,
              transition: 'border 0.3s ease',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <span style={{ color: THEME.colors.amber, fontWeight: 700 }}>03</span>
              <span style={{ fontFamily: THEME.typography.mono, fontSize: 13, fontWeight: 700, color: THEME.colors.textPrimary }}>
                PRE-COMPUTED BACKGROUND EXECUTION
              </span>
            </div>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 14, color: THEME.colors.textMuted, margin: 0, lineHeight: 1.4 }}>
              Overview renders immediately. Briefings persist alongside full provenance (Ollama · Gemma 3:4b).
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
