import React from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { BackgroundGrid } from '../components/BackgroundGrid';
import { BrowserFrame } from '../components/BrowserFrame';
import { THEME } from '../theme';

export const Scene5AskPaddock: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Question typing simulation (frames 15–70)
  const fullQuestion = 'What is the latest Red Bull improvement?';
  const charsTyped = Math.floor(
    interpolate(frame, [15, 65], [0, fullQuestion.length], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    })
  );
  const currentTyped = fullQuestion.slice(0, charsTyped);

  // Transition from input to answer (around frame 75)
  const answerReveal = spring({
    frame: frame - 70,
    fps,
    config: { damping: 14, mass: 0.8 },
  });

  // Vertical scroll across the genuine Ask Paddock screenshot
  // Frame 70-220: Focus on Answer with Citation badges [S1, S5]
  // Frame 220-330: Focus on Unresolved section
  // Frame 330-420: Focus on S1/S2 source evidence accordion
  const screenshotY = interpolate(frame, [70, 220, 330, 420], [-100, -180, -320, -400], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Callout badges for research features
  const badge1 = spring({ frame: frame - 90, fps, config: { damping: 14, mass: 0.7 } });
  const badge2 = spring({ frame: frame - 230, fps, config: { damping: 14, mass: 0.7 } });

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
      <BackgroundGrid timecode="SCENE 05 // ASK PADDOCK" category="CITATION-GROUNDED INVESTIGATION" />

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
        {/* Left: Browser Window */}
        <div style={{ flex: '0 0 1020px', height: 780, position: 'relative' }}>
          <BrowserFrame url="https://your-paddock-web.onrender.com/ask" width="100%" height="100%">
            <div style={{ width: '100%', height: '100%', overflow: 'hidden', position: 'relative', backgroundColor: '#0B0B0D' }}>
              {/* If before frame 75: show interactive question prompt */}
              {frame < 75 ? (
                <div
                  style={{
                    padding: 40,
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    justifyContent: 'center',
                    height: '100%',
                  }}
                >
                  <div
                    style={{
                      width: '100%',
                      maxWidth: 840,
                      padding: 28,
                      borderRadius: 14,
                      backgroundColor: THEME.colors.bgCard,
                      border: `1px solid ${THEME.colors.border}`,
                      boxShadow: '0 12px 32px rgba(0, 0, 0, 0.4)',
                    }}
                  >
                    <div style={{ fontFamily: THEME.typography.mono, fontSize: 12, color: THEME.colors.textDim, marginBottom: 10 }}>
                      INVESTIGATION QUERY
                    </div>
                    <div
                      style={{
                        fontFamily: THEME.typography.headline,
                        fontSize: 24,
                        fontWeight: 600,
                        color: THEME.colors.textPrimary,
                        minHeight: 36,
                        display: 'flex',
                        alignItems: 'center',
                        gap: 4,
                      }}
                    >
                      <span>{currentTyped}</span>
                      <span
                        style={{
                          display: 'inline-block',
                          width: 2,
                          height: 26,
                          backgroundColor: THEME.colors.red,
                        }}
                      />
                    </div>

                    <div style={{ display: 'flex', gap: 20, marginTop: 24, paddingTop: 16, borderTop: `1px solid ${THEME.colors.border}` }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: THEME.colors.textMuted }}>
                        <span style={{ color: THEME.colors.red }}>☑</span> Retrieve stored evidence first
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: THEME.colors.textMuted }}>
                        <span style={{ color: THEME.colors.red }}>☑</span> Validate citation tags [S1...S5]
                      </div>
                    </div>
                  </div>
                </div>
              ) : (
                /* Real Ask Paddock result screenshot with zero horizontal clipping */
                <div
                  style={{
                    width: '100%',
                    transform: `translateY(${screenshotY}px)`,
                    opacity: answerReveal,
                  }}
                >
                  <Img
                    src={staticFile('screenshots/05-ask.png')}
                    style={{ width: '100%', height: 'auto', display: 'block' }}
                  />
                </div>
              )}

              {/* Dynamic citation highlight boxes */}
              {frame >= 90 && frame < 220 && (
                <div
                  style={{
                    position: 'absolute',
                    top: 195,
                    left: 20,
                    right: 20,
                    height: 150,
                    border: `2px solid ${THEME.colors.red}`,
                    borderRadius: 10,
                    boxShadow: '0 0 24px rgba(225, 6, 0, 0.4), inset 0 0 16px rgba(225, 6, 0, 0.08)',
                    pointerEvents: 'none',
                  }}
                />
              )}
              {frame >= 220 && (
                <div
                  style={{
                    position: 'absolute',
                    top: 160,
                    left: 20,
                    right: 20,
                    height: 140,
                    border: `2px solid ${THEME.colors.amber}`,
                    borderRadius: 10,
                    boxShadow: '0 0 24px rgba(245, 158, 11, 0.4), inset 0 0 16px rgba(245, 158, 11, 0.08)',
                    pointerEvents: 'none',
                  }}
                />
              )}
            </div>
          </BrowserFrame>
        </div>

        {/* Right: Technical Explanation Column */}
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
              ★ RETRIEVAL-FIRST INVESTIGATION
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
              Ask Paddock
            </h2>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 16, color: THEME.colors.textMuted, marginTop: 8 }}>
              Evidence pack retrieved BEFORE model inference. Every citation links to persistent database items.
            </p>
          </div>

          {/* Badge 1: Citation Verification */}
          <div
            style={{
              padding: 20,
              borderRadius: 12,
              backgroundColor: THEME.colors.bgCard,
              border: `1px solid ${frame < 220 ? THEME.colors.red : THEME.colors.border}`,
              opacity: badge1,
              transform: `translateX(${(1 - badge1) * 30}px)`,
              transition: 'border 0.3s ease',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <span style={{ color: THEME.colors.red, fontWeight: 700 }}>01</span>
              <span style={{ fontFamily: THEME.typography.mono, fontSize: 13, fontWeight: 700, color: THEME.colors.textPrimary }}>
                EXPLICIT CITATION LABELS [S1...S5]
              </span>
            </div>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 14, color: THEME.colors.textMuted, margin: 0, lineHeight: 1.4 }}>
              The model cannot invent sources. Any citation not present in the internal evidence pack is rejected.
            </p>
          </div>

          {/* Badge 2: Honest Uncertainty */}
          <div
            style={{
              padding: 20,
              borderRadius: 12,
              backgroundColor: THEME.colors.bgCard,
              border: `1px solid ${frame >= 220 ? THEME.colors.amber : THEME.colors.border}`,
              opacity: badge2,
              transform: `translateX(${(1 - badge2) * 30}px)`,
              transition: 'border 0.3s ease',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <span style={{ color: THEME.colors.amber, fontWeight: 700 }}>02</span>
              <span style={{ fontFamily: THEME.typography.mono, fontSize: 13, fontWeight: 700, color: THEME.colors.textPrimary }}>
                HONEST UNCERTAINTY HANDLING
              </span>
            </div>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 14, color: THEME.colors.textMuted, margin: 0, lineHeight: 1.4 }}>
              When reporting mentions “two key focus areas” without identifying the parts, Ask Paddock explicitly notes it as unresolved.
            </p>
          </div>

          {/* Provenance Box */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 12,
              padding: '12px 16px',
              borderRadius: 8,
              backgroundColor: 'rgba(255, 255, 255, 0.04)',
              border: `1px solid ${THEME.colors.border}`,
              fontFamily: THEME.typography.mono,
              fontSize: 12,
              color: THEME.colors.textDim,
            }}
          >
            <span>PROVENANCE:</span>
            <span style={{ color: THEME.colors.textSecondary }}>Ollama · Gemma 3:4b · Stored Only · 132.4s</span>
          </div>
        </div>
      </div>
    </div>
  );
};
