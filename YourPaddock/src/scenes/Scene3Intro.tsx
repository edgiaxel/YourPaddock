import React from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { BackgroundGrid } from '../components/BackgroundGrid';
import { BrowserFrame } from '../components/BrowserFrame';
import { TopNavIsland } from '../components/TopNavIsland';
import { THEME } from '../theme';

export const Scene3Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Phase 1: Brand reveal (frames 0–90)
  // Phase 2: Architecture Pipeline (frames 90–230)
  // Phase 3: Interface Camera Pan (frames 230–390)

  const brandSpring = spring({ frame: frame - 5, fps, config: { damping: 14, mass: 0.8 } });

  const pipeline = [
    { step: '01', title: 'SOURCES', detail: 'F1, FIA, BBC, Autosport, RaceFans' },
    { step: '02', title: 'INGESTION', detail: 'SHA-256 Hash & Version History' },
    { step: '03', title: 'GROUPING', detail: 'Deterministic Entity Matching' },
    { step: '04', title: 'EVIDENCE', detail: 'Facts vs Inferences Separated' },
    { step: '05', title: 'BRIEFING', detail: 'Paddock Pulse Synthesis' },
  ];

  // Pipeline appearance (frames 90 to 220)
  const pipelineOpacity = interpolate(frame, [80, 100, 210, 230], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // UI Camera pan & zoom into overview (frames 220 to 390)
  const uiOpacity = interpolate(frame, [220, 245], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const uiScale = interpolate(frame, [220, 390], [0.92, 1.02], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const uiTranslateY = interpolate(frame, [220, 390], [30, -10], {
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
      }}
    >
      <BackgroundGrid timecode="SCENE 03 // ARCHITECTURE & REVEAL" category="YOUR PADDOCK // SYSTEM LAUNCH" />

      {/* Floating Top Nav Island Header */}
      <div
        style={{
          position: 'absolute',
          top: 64,
          left: 0,
          right: 0,
          display: 'flex',
          justifyContent: 'center',
          zIndex: 40,
          opacity: brandSpring,
          transform: `translateY(${(1 - brandSpring) * -20}px)`,
        }}
      >
        <TopNavIsland activeTab="overview" />
      </div>

      {/* Brand Hero (Phase 1: frames 0-95) */}
      {frame < 100 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            textAlign: 'center',
            opacity: interpolate(frame, [0, 15, 80, 95], [0, 1, 1, 0]),
            zIndex: 30,
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 16,
              marginBottom: 20,
            }}
          >
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none">
              <path
                d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1v18"
                stroke={THEME.colors.red}
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <h1
              style={{
                fontFamily: THEME.typography.headline,
                fontWeight: 900,
                fontSize: 72,
                letterSpacing: '-0.03em',
                color: THEME.colors.textPrimary,
                margin: 0,
              }}
            >
              Your Paddock
            </h1>
          </div>

          <div
            style={{
              fontFamily: THEME.typography.headline,
              fontSize: 28,
              fontWeight: 500,
              color: THEME.colors.textSecondary,
              maxWidth: 820,
              lineHeight: 1.4,
            }}
          >
            “Every development. One briefing. Understand the story behind the timing screen.”
          </div>

          <div
            style={{
              marginTop: 28,
              fontFamily: THEME.typography.mono,
              fontSize: 14,
              letterSpacing: '0.15em',
              color: THEME.colors.textDim,
              textTransform: 'uppercase',
            }}
          >
            Change-Aware F1 Intelligence Platform
          </div>
        </div>
      )}

      {/* Architecture Pipeline (Phase 2: frames 90–225) */}
      {frame >= 80 && frame <= 235 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            opacity: pipelineOpacity,
            zIndex: 30,
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              fontFamily: THEME.typography.mono,
              fontSize: 14,
              letterSpacing: '0.25em',
              color: THEME.colors.red,
              textTransform: 'uppercase',
              fontWeight: 700,
              marginBottom: 28,
            }}
          >
            EVIDENCE-GROUNDED PIPELINE
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            {pipeline.map((item, idx) => {
              const itemSpring = spring({
                frame: frame - 90 - idx * 8,
                fps,
                config: { damping: 14, mass: 0.7 },
              });

              return (
                <React.Fragment key={idx}>
                  <div
                    style={{
                      width: 220,
                      padding: '24px 18px',
                      borderRadius: 14,
                      backgroundColor: THEME.colors.bgCard,
                      border: `1px solid ${idx === 4 ? THEME.colors.red : THEME.colors.borderLight}`,
                      boxShadow: idx === 4 ? `0 0 24px rgba(225, 6, 0, 0.25)` : '0 12px 32px rgba(0, 0, 0, 0.5)',
                      transform: `scale(${itemSpring})`,
                      opacity: itemSpring,
                      textAlign: 'center',
                    }}
                  >
                    <div style={{ fontFamily: THEME.typography.mono, fontSize: 12, color: THEME.colors.textDim, marginBottom: 6 }}>
                      PHASE {item.step}
                    </div>
                    <div
                      style={{
                        fontFamily: THEME.typography.headline,
                        fontSize: 16,
                        fontWeight: 800,
                        letterSpacing: '0.05em',
                        color: idx === 4 ? THEME.colors.red : THEME.colors.textPrimary,
                        marginBottom: 8,
                      }}
                    >
                      {item.title}
                    </div>
                    <div style={{ fontFamily: THEME.typography.headline, fontSize: 12, color: THEME.colors.textMuted, lineHeight: 1.4 }}>
                      {item.detail}
                    </div>
                  </div>

                  {idx < pipeline.length - 1 && (
                    <div style={{ color: THEME.colors.red, fontSize: 20, opacity: itemSpring }}>
                      →
                    </div>
                  )}
                </React.Fragment>
              );
            })}
          </div>
        </div>
      )}

      {/* Genuine Application Interface Camera Zoom (Phase 3: frames 220–390) */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          paddingTop: 80,
          opacity: uiOpacity,
          transform: `scale(${uiScale}) translateY(${uiTranslateY}px)`,
          zIndex: 20,
        }}
      >
        <BrowserFrame url="https://your-paddock-web.onrender.com/overview" width={1380} height={800}>
          <div style={{ width: '100%', height: '100%', overflow: 'hidden', position: 'relative', display: 'flex', justifyContent: 'center' }}>
            <Img
              src={staticFile('screenshots/01-overview.png')}
              style={{
                width: '100%',
                maxWidth: 1380,
                height: 'auto',
                display: 'block',
              }}
            />
          </div>
        </BrowserFrame>
      </div>
    </div>
  );
};
