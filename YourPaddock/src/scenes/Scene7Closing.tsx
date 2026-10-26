import React from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { BackgroundGrid } from '../components/BackgroundGrid';
import { THEME } from '../theme';

export const Scene7Closing: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const logoSpring = spring({ frame: frame - 10, fps, config: { damping: 14, mass: 0.8 } });
  const taglineSpring = spring({ frame: frame - 30, fps, config: { damping: 14, mass: 0.8 } });
  const linksSpring = spring({ frame: frame - 55, fps, config: { damping: 14, mass: 0.8 } });
  const pillarsSpring = spring({ frame: frame - 80, fps, config: { damping: 14, mass: 0.8 } });

  // Finish line checkerboard / racing line reveal
  const finishLineWidth = interpolate(frame, [0, 60], [0, 100], {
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
      <BackgroundGrid timecode="SCENE 07 // PRODUCT REVEAL" category="YOUR PADDOCK // SUMMARY" />

      {/* Red racing finish line */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: '50%',
          transform: 'translateX(-50%)',
          width: `${finishLineWidth}%`,
          height: 6,
          backgroundColor: THEME.colors.red,
          boxShadow: `0 0 24px ${THEME.colors.red}`,
        }}
      />

      {/* Main Closing Hero Content */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          textAlign: 'center',
          padding: '0 120px',
          zIndex: 20,
        }}
      >
        {/* Brand Identity */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 20,
            marginBottom: 20,
            opacity: logoSpring,
            transform: `scale(${0.92 + logoSpring * 0.08})`,
          }}
        >
          <div
            style={{
              width: 72,
              height: 72,
              borderRadius: 18,
              backgroundColor: 'rgba(225, 6, 0, 0.15)',
              border: `2px solid ${THEME.colors.red}`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              boxShadow: '0 0 32px rgba(225, 6, 0, 0.4)',
            }}
          >
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none">
              <path
                d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1v18"
                stroke={THEME.colors.red}
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>

          <h1
            style={{
              fontFamily: THEME.typography.headline,
              fontWeight: 900,
              fontSize: 76,
              letterSpacing: '-0.03em',
              color: THEME.colors.textPrimary,
              margin: 0,
            }}
          >
            Your Paddock
          </h1>
        </div>

        {/* Tagline */}
        <div
          style={{
            fontFamily: THEME.typography.headline,
            fontSize: 34,
            fontWeight: 700,
            color: THEME.colors.textSecondary,
            letterSpacing: '-0.01em',
            marginBottom: 44,
            opacity: taglineSpring,
            transform: `translateY(${(1 - taglineSpring) * 20}px)`,
          }}
        >
          Less tab juggling. <span style={{ color: THEME.colors.red }}>More informed race watching.</span>
        </div>

        {/* Core Pillars Grid */}
        <div
          style={{
            display: 'flex',
            gap: 24,
            marginBottom: 48,
            opacity: pillarsSpring,
            transform: `translateY(${(1 - pillarsSpring) * 20}px)`,
          }}
        >
          {[
            { label: 'INGESTION', desc: 'Content Hashes & History' },
            { label: 'PULSE', desc: 'Pre-computed Briefings' },
            { label: 'ASK PADDOCK', desc: 'Strict Citation Validation' },
            { label: 'RACE CENTRE', desc: 'Jolpica Results & Trends' },
          ].map((pill, i) => (
            <div
              key={i}
              style={{
                width: 220,
                padding: '16px 20px',
                borderRadius: 12,
                backgroundColor: THEME.colors.bgCard,
                border: `1px solid ${THEME.colors.borderLight}`,
                boxShadow: '0 8px 24px rgba(0, 0, 0, 0.4)',
                textAlign: 'center',
              }}
            >
              <div
                style={{
                  fontFamily: THEME.typography.mono,
                  fontSize: 12,
                  fontWeight: 700,
                  color: THEME.colors.red,
                  letterSpacing: '0.1em',
                  marginBottom: 4,
                }}
              >
                {pill.label}
              </div>
              <div
                style={{
                  fontFamily: THEME.typography.headline,
                  fontSize: 13,
                  color: THEME.colors.textMuted,
                }}
              >
                {pill.desc}
              </div>
            </div>
          ))}
        </div>

        {/* Prominent URLs Container */}
        <div
          style={{
            display: 'flex',
            gap: 28,
            opacity: linksSpring,
            transform: `translateY(${(1 - linksSpring) * 20}px)`,
          }}
        >
          {/* GitHub Repo */}
          <div
            style={{
              padding: '16px 36px',
              borderRadius: 12,
              backgroundColor: 'rgba(255, 255, 255, 0.05)',
              border: `1px solid ${THEME.colors.borderLight}`,
              display: 'flex',
              alignItems: 'center',
              gap: 14,
              boxShadow: '0 8px 32px rgba(0, 0, 0, 0.5)',
            }}
          >
            <span style={{ fontSize: 20 }}>📦</span>
            <div style={{ textAlign: 'left' }}>
              <div style={{ fontFamily: THEME.typography.mono, fontSize: 11, color: THEME.colors.textDim }}>
                GITHUB REPOSITORY
              </div>
              <div style={{ fontFamily: THEME.typography.mono, fontSize: 16, fontWeight: 700, color: THEME.colors.textPrimary }}>
                https://github.com/edgiaxel/YourPaddock
              </div>
            </div>
          </div>

          {/* Web App */}
          <div
            style={{
              padding: '16px 36px',
              borderRadius: 12,
              backgroundColor: 'rgba(225, 6, 0, 0.12)',
              border: `1px solid rgba(225, 6, 0, 0.4)`,
              display: 'flex',
              alignItems: 'center',
              gap: 14,
              boxShadow: '0 8px 32px rgba(225, 6, 0, 0.25)',
            }}
          >
            <span style={{ fontSize: 20 }}>🏎️</span>
            <div style={{ textAlign: 'left' }}>
              <div style={{ fontFamily: THEME.typography.mono, fontSize: 11, color: THEME.colors.red }}>
                LIVE DEPLOYMENT
              </div>
              <div style={{ fontFamily: THEME.typography.mono, fontSize: 16, fontWeight: 700, color: THEME.colors.textPrimary }}>
                https://your-paddock-web.onrender.com
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
