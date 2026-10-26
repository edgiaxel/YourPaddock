import React from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { BackgroundGrid } from '../components/BackgroundGrid';
import { THEME } from '../theme';

export const Scene2Problem: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Cards representation of multiple news outlets
  const cards = [
    {
      source: 'BBC Sport',
      category: 'Report',
      title: 'Verstappen baffled after missing out on Austin pole',
      time: 'Sun 25 Oct, 17:24',
      badge: 'Unverified Quote',
      x: -420,
      y: -140,
      rot: -4,
      delay: 5,
    },
    {
      source: 'Autosport',
      category: 'Technical',
      title: 'Verstappen enjoys promising start to US GP - Red Bull pinpoints areas of improvement',
      time: 'Sat 24 Oct, 15:12',
      badge: 'Claim Discrepancy',
      x: 380,
      y: -160,
      rot: 3,
      delay: 20,
    },
    {
      source: 'Motorsport.com',
      category: 'Paddock Rumour',
      title: "Red Bull is now F1's 'most consistently quick car' says Piastri",
      time: 'Sun 25 Oct, 14:02',
      badge: 'Competitor Opinion',
      x: -360,
      y: 180,
      rot: 2,
      delay: 35,
    },
    {
      source: 'RaceFans',
      category: 'Analysis',
      title: 'How Lawson helped Lindblad by sacrificing his Q3 run',
      time: 'Sun 25 Oct, 17:24',
      badge: 'Team Strategy',
      x: 390,
      y: 170,
      rot: -3,
      delay: 50,
    },
  ];

  // Transition to central focal message after frame 120
  const messageProgress = spring({
    frame: frame - 110,
    fps,
    config: { damping: 14, mass: 0.8 },
  });

  // Dimming background cards when central thesis hits
  const cardsDim = interpolate(frame, [110, 160], [1, 0.28], {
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
      <BackgroundGrid timecode="SCENE 02 // TAB OVERLOAD" category="THE FRAGMENTATION PROBLEM" />

      {/* Floating Outlets Collage */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        {cards.map((card, i) => {
          const cardSpring = spring({
            frame: frame - card.delay,
            fps,
            config: { damping: 12, mass: 0.7 },
          });

          return (
            <div
              key={i}
              style={{
                position: 'absolute',
                width: 460,
                padding: 24,
                borderRadius: 12,
                backgroundColor: THEME.colors.bgCard,
                border: `1px solid ${THEME.colors.border}`,
                boxShadow: '0 16px 40px rgba(0, 0, 0, 0.65)',
                transform: `
                  translate(${card.x}px, ${card.y}px)
                  rotate(${card.rot}deg)
                  scale(${cardSpring})
                `,
                opacity: cardSpring * cardsDim,
                pointerEvents: 'none',
              }}
            >
              {/* Header */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <span
                  style={{
                    fontFamily: THEME.typography.mono,
                    fontSize: 12,
                    fontWeight: 700,
                    letterSpacing: '0.1em',
                    color: THEME.colors.red,
                    textTransform: 'uppercase',
                  }}
                >
                  {card.source}
                </span>
                <span
                  style={{
                    padding: '2px 8px',
                    borderRadius: 9999,
                    backgroundColor: 'rgba(255, 255, 255, 0.08)',
                    fontFamily: THEME.typography.mono,
                    fontSize: 11,
                    color: THEME.colors.textMuted,
                  }}
                >
                  {card.category}
                </span>
              </div>

              {/* Title */}
              <div
                style={{
                  fontFamily: THEME.typography.headline,
                  fontSize: 18,
                  fontWeight: 700,
                  color: THEME.colors.textPrimary,
                  lineHeight: 1.35,
                  marginBottom: 16,
                }}
              >
                {card.title}
              </div>

              {/* Footer */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontFamily: THEME.typography.mono, fontSize: 11, color: THEME.colors.textDim }}>
                  {card.time}
                </span>
                <span
                  style={{
                    fontSize: 11,
                    fontFamily: THEME.typography.mono,
                    color: THEME.colors.amber,
                    padding: '2px 8px',
                    borderRadius: 4,
                    backgroundColor: 'rgba(245, 158, 11, 0.1)',
                    border: '1px solid rgba(245, 158, 11, 0.25)',
                  }}
                >
                  {card.badge}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Central High-Impact Editorial Message */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          textAlign: 'center',
          padding: '0 140px',
          zIndex: 20,
          opacity: messageProgress,
          transform: `scale(${0.92 + messageProgress * 0.08})`,
        }}
      >
        <div
          style={{
            padding: '40px 60px',
            borderRadius: 20,
            backgroundColor: 'rgba(11, 11, 13, 0.92)',
            backdropFilter: 'blur(24px)',
            border: `1px solid ${THEME.colors.borderLight}`,
            boxShadow: '0 32px 80px rgba(0, 0, 0, 0.85)',
            maxWidth: 1080,
          }}
        >
          <div
            style={{
              fontFamily: THEME.typography.mono,
              fontSize: 13,
              letterSpacing: '0.25em',
              color: THEME.colors.red,
              textTransform: 'uppercase',
              marginBottom: 16,
              fontWeight: 700,
            }}
          >
            THE INFORMATION GAP
          </div>

          <h2
            style={{
              fontFamily: THEME.typography.headline,
              fontWeight: 800,
              fontSize: 48,
              lineHeight: 1.2,
              letterSpacing: '-0.02em',
              color: THEME.colors.textPrimary,
              margin: 0,
            }}
          >
            The problem is <span style={{ color: THEME.colors.red }}>not</span> a shortage of news.
          </h2>

          <h3
            style={{
              fontFamily: THEME.typography.headline,
              fontWeight: 700,
              fontSize: 36,
              lineHeight: 1.3,
              letterSpacing: '-0.01em',
              color: THEME.colors.textSecondary,
              marginTop: 16,
            }}
          >
            It is the manual labor required to connect the reporting.
          </h3>

          <div
            style={{
              display: 'flex',
              justifyContent: 'center',
              gap: 36,
              marginTop: 36,
              paddingTop: 28,
              borderTop: `1px solid ${THEME.colors.border}`,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ color: THEME.colors.red }}>✕</span>
              <span style={{ fontFamily: THEME.typography.headline, fontSize: 16, color: THEME.colors.textMuted }}>
                Endless browser tabs
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ color: THEME.colors.red }}>✕</span>
              <span style={{ fontFamily: THEME.typography.headline, fontSize: 16, color: THEME.colors.textMuted }}>
                Contradictory claims
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ color: THEME.colors.red }}>✕</span>
              <span style={{ fontFamily: THEME.typography.headline, fontSize: 16, color: THEME.colors.textMuted }}>
                Disconnected timing data
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
