import React from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { BackgroundGrid } from '../components/BackgroundGrid';
import { BrowserFrame } from '../components/BrowserFrame';
import { THEME } from '../theme';

export const Scene6RaceIntel: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Phase 1 (frames 0–180): Race Centre & Schedule (04-race.png)
  // Phase 2 (frames 180–360): Trends & Finishing Position (06-trends.png)

  const isTrendsPhase = frame >= 180;

  // Calibrated vertical scrolls with zero horizontal clipping
  const raceScrollY = interpolate(frame, [0, 180], [-80, -260], {
    extrapolateRight: 'clamp',
  });

  const trendsScrollY = interpolate(frame, [180, 360], [-20, -180], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const cardProgress1 = spring({ frame: frame - 15, fps, config: { damping: 14, mass: 0.7 } });
  const cardProgress2 = spring({ frame: frame - 190, fps, config: { damping: 14, mass: 0.7 } });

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
      <BackgroundGrid timecode="SCENE 06 // RACE CENTRE" category="STRUCTURED F1 DATA & CONTEXT" />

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
          <BrowserFrame
            url={isTrendsPhase ? 'https://your-paddock-web.onrender.com/overview#trends' : 'https://your-paddock-web.onrender.com/races'}
            width="100%"
            height="100%"
          >
            <div style={{ width: '100%', height: '100%', overflow: 'hidden', position: 'relative', backgroundColor: '#0B0B0D' }}>
              {!isTrendsPhase ? (
                /* Race Centre View */
                <div
                  style={{
                    width: '100%',
                    transform: `translateY(${raceScrollY}px)`,
                  }}
                >
                  <Img
                    src={staticFile('screenshots/04-race.png')}
                    style={{ width: '100%', height: 'auto', display: 'block' }}
                  />
                </div>
              ) : (
                /* Trends & Standings View */
                <div
                  style={{
                    width: '100%',
                    transform: `translateY(${trendsScrollY}px)`,
                  }}
                >
                  <Img
                    src={staticFile('screenshots/06-trends.png')}
                    style={{ width: '100%', height: 'auto', display: 'block' }}
                  />
                </div>
              )}

              {/* Attribution overlay */}
              <div
                style={{
                  position: 'absolute',
                  bottom: 20,
                  left: 20,
                  padding: '8px 14px',
                  borderRadius: 6,
                  backgroundColor: 'rgba(11, 11, 13, 0.92)',
                  border: `1px solid ${THEME.colors.border}`,
                  fontFamily: THEME.typography.mono,
                  fontSize: 11,
                  color: THEME.colors.textMuted,
                }}
              >
                DATA SOURCE: Jolpica-F1 (CC BY-NC-SA 4.0) · UTC Times Auto-Converted
              </div>
            </div>
          </BrowserFrame>
        </div>

        {/* Right: Feature Descriptions */}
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
              ★ RACE CENTRE & TRENDS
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
              Race Intelligence
            </h2>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 16, color: THEME.colors.textMuted, marginTop: 8 }}>
              Connecting the story behind the timing screen with verified structured race results.
            </p>
          </div>

          {/* Card 1: Weekend Schedule & Results */}
          <div
            style={{
              padding: 20,
              borderRadius: 12,
              backgroundColor: THEME.colors.bgCard,
              border: `1px solid ${!isTrendsPhase ? THEME.colors.red : THEME.colors.border}`,
              opacity: cardProgress1,
              transform: `translateX(${(1 - cardProgress1) * 30}px)`,
              transition: 'border 0.3s ease',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <span style={{ color: THEME.colors.red, fontWeight: 700 }}>01</span>
              <span style={{ fontFamily: THEME.typography.mono, fontSize: 13, fontWeight: 700, color: THEME.colors.textPrimary }}>
                COMPLETE GRAND PRIX SCHEDULES
              </span>
            </div>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 14, color: THEME.colors.textMuted, margin: 0, lineHeight: 1.4 }}>
              Chronological 2026 season calendar, session schedules (FP1, FP2, FP3, Qualifying, Sprint, Race), and automatic timezone conversion.
            </p>
          </div>

          {/* Card 2: Honest Trendlines */}
          <div
            style={{
              padding: 20,
              borderRadius: 12,
              backgroundColor: THEME.colors.bgCard,
              border: `1px solid ${isTrendsPhase ? THEME.colors.red : THEME.colors.border}`,
              opacity: isTrendsPhase ? cardProgress2 : 0.6,
              transform: isTrendsPhase ? `translateX(${(1 - cardProgress2) * 30}px)` : 'none',
              transition: 'all 0.3s ease',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <span style={{ color: THEME.colors.red, fontWeight: 700 }}>02</span>
              <span style={{ fontFamily: THEME.typography.mono, fontSize: 13, fontWeight: 700, color: THEME.colors.textPrimary }}>
                PROVENANCE-GROUNDED TRENDS
              </span>
            </div>
            <p style={{ fontFamily: THEME.typography.headline, fontSize: 14, color: THEME.colors.textMuted, margin: 0, lineHeight: 1.4 }}>
              Driver finishing trends and cumulative constructor points without false causality claims. Clear distinction between pace and position.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
