import React from 'react';
import { Img, staticFile } from 'remotion';
import { BackgroundGrid } from './components/BackgroundGrid';
import { BrowserFrame } from './components/BrowserFrame';
import { THEME } from './theme';

export const Thumbnail: React.FC = () => {
  return (
    <div
      style={{
        position: 'relative',
        width: 1920,
        height: 1080,
        backgroundColor: THEME.colors.bg,
        overflow: 'hidden',
        fontFamily: THEME.typography.headline,
      }}
    >
      <BackgroundGrid timecode="F1 2026 // INTELLIGENCE" category="AI BRIEFING & TELEMETRY" />

      {/* Red accent glow in top right */}
      <div
        style={{
          position: 'absolute',
          top: -100,
          right: -100,
          width: 700,
          height: 700,
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(225, 6, 0, 0.22) 0%, transparent 70%)',
          pointerEvents: 'none',
        }}
      />

      {/* Main Split Layout */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '80px 90px 60px 90px',
          gap: 60,
        }}
      >
        {/* Left: Punchy High-Contrast Editorial Typography */}
        <div
          style={{
            flex: '0 0 740px',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'center',
            zIndex: 10,
          }}
        >
          {/* Brand Tag */}
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 10,
              padding: '8px 18px',
              borderRadius: 9999,
              backgroundColor: 'rgba(225, 6, 0, 0.15)',
              border: '1.5px solid rgba(225, 6, 0, 0.5)',
              width: 'fit-content',
              marginBottom: 24,
            }}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
              <path
                d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1v18"
                stroke={THEME.colors.red}
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span
              style={{
                fontFamily: THEME.typography.mono,
                fontSize: 14,
                fontWeight: 800,
                letterSpacing: '0.15em',
                color: THEME.colors.textPrimary,
                textTransform: 'uppercase',
              }}
            >
              YOUR PADDOCK // AI INTELLIGENCE
            </span>
          </div>

          {/* Main Hook Headline */}
          <h1
            style={{
              fontSize: 76,
              fontWeight: 900,
              lineHeight: 1.05,
              letterSpacing: '-0.04em',
              color: THEME.colors.textPrimary,
              margin: 0,
              textTransform: 'uppercase',
            }}
          >
            UNDERSTAND <br />
            THE <span style={{ color: THEME.colors.red }}>STORY</span> <br />
            BEHIND THE SCREEN.
          </h1>

          {/* Value Badges */}
          <div
            style={{
              display: 'flex',
              gap: 14,
              marginTop: 36,
            }}
          >
            <div
              style={{
                padding: '10px 16px',
                borderRadius: 8,
                backgroundColor: 'rgba(255, 255, 255, 0.06)',
                border: `1px solid ${THEME.colors.borderLight}`,
                fontFamily: THEME.typography.mono,
                fontSize: 14,
                fontWeight: 700,
                color: THEME.colors.textSecondary,
              }}
            >
              ⚡ PADDOCK PULSE
            </div>
            <div
              style={{
                padding: '10px 16px',
                borderRadius: 8,
                backgroundColor: 'rgba(255, 255, 255, 0.06)',
                border: `1px solid ${THEME.colors.borderLight}`,
                fontFamily: THEME.typography.mono,
                fontSize: 14,
                fontWeight: 700,
                color: THEME.colors.textSecondary,
              }}
            >
              🔍 ASK PADDOCK
            </div>
            <div
              style={{
                padding: '10px 16px',
                borderRadius: 8,
                backgroundColor: 'rgba(225, 6, 0, 0.15)',
                border: `1px solid rgba(225, 6, 0, 0.4)`,
                fontFamily: THEME.typography.mono,
                fontSize: 14,
                fontWeight: 700,
                color: THEME.colors.red,
              }}
            >
              LOCAL GEMMA
            </div>
          </div>
        </div>

        {/* Right: Angled Real Application Card (Paddock Pulse + Citations) */}
        <div
          style={{
            flex: 1,
            height: 820,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            position: 'relative',
          }}
        >
          {/* Angled background card (Ask Paddock) */}
          <div
            style={{
              position: 'absolute',
              top: 60,
              right: -30,
              width: 780,
              height: 580,
              borderRadius: 16,
              overflow: 'hidden',
              transform: 'rotate(6deg) scale(0.92)',
              opacity: 0.5,
              border: `1px solid ${THEME.colors.border}`,
              boxShadow: '0 24px 60px rgba(0, 0, 0, 0.8)',
            }}
          >
            <Img
              src={staticFile('screenshots/05-ask.png')}
              style={{ width: '100%', height: 'auto', display: 'block' }}
            />
          </div>

          {/* Foreground focused Browser Frame (Paddock Pulse briefing) */}
          <div
            style={{
              position: 'absolute',
              top: 40,
              left: 20,
              width: 860,
              height: 640,
              transform: 'rotate(-2deg)',
              zIndex: 20,
            }}
          >
            <BrowserFrame url="https://your-paddock-web.onrender.com" width="100%" height="100%">
              <div
                style={{
                  width: '100%',
                  height: '100%',
                  overflow: 'hidden',
                  position: 'relative',
                  backgroundColor: '#0B0B0D',
                }}
              >
                <div style={{ width: '100%', transform: 'translateY(-130px)' }}>
                  <Img
                    src={staticFile('screenshots/01-overview.png')}
                    style={{ width: '100%', height: 'auto', display: 'block' }}
                  />
                </div>

                {/* Red highlight badge over the briefing headline */}
                <div
                  style={{
                    position: 'absolute',
                    top: 155,
                    left: 20,
                    right: 20,
                    height: 195,
                    border: `2.5px solid ${THEME.colors.red}`,
                    borderRadius: 10,
                    boxShadow: '0 0 32px rgba(225, 6, 0, 0.5), inset 0 0 16px rgba(225, 6, 0, 0.1)',
                    pointerEvents: 'none',
                  }}
                />
              </div>
            </BrowserFrame>
          </div>

          {/* Pop-out Floating Evidence Badge */}
          <div
            style={{
              position: 'absolute',
              bottom: 40,
              right: 40,
              padding: '16px 24px',
              borderRadius: 12,
              backgroundColor: 'rgba(20, 20, 24, 0.95)',
              border: `1px solid ${THEME.colors.red}`,
              boxShadow: '0 16px 40px rgba(0, 0, 0, 0.75), 0 0 20px rgba(225, 6, 0, 0.3)',
              display: 'flex',
              alignItems: 'center',
              gap: 16,
              zIndex: 30,
            }}
          >
            <div
              style={{
                width: 44,
                height: 44,
                borderRadius: 10,
                backgroundColor: 'rgba(225, 6, 0, 0.15)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: 22,
                color: THEME.colors.red,
              }}
            >
              ✓
            </div>
            <div>
              <div style={{ fontFamily: THEME.typography.mono, fontSize: 11, color: THEME.colors.textDim }}>
                VERIFIED CITATIONS
              </div>
              <div style={{ fontFamily: THEME.typography.headline, fontSize: 16, fontWeight: 800, color: THEME.colors.textPrimary }}>
                Grounded in Real Data [S1...S5]
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
