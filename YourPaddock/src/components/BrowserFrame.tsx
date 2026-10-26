import React from 'react';
import { THEME } from '../theme';

interface Props {
  url?: string;
  children: React.ReactNode;
  width?: number | string;
  height?: number | string;
  scale?: number;
  translateX?: number;
  translateY?: number;
  opacity?: number;
}

export const BrowserFrame: React.FC<Props> = ({
  url = 'https://your-paddock-web.onrender.com/overview',
  children,
  width = 1120,
  height = 720,
  scale = 1,
  translateX = 0,
  translateY = 0,
  opacity = 1,
}) => {
  return (
    <div
      style={{
        width,
        height,
        borderRadius: 16,
        backgroundColor: THEME.colors.bgCard,
        border: `1px solid ${THEME.colors.border}`,
        boxShadow: '0 24px 64px -12px rgba(0, 0, 0, 0.75), 0 0 0 1px rgba(255, 255, 255, 0.05)',
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        transform: `translate(${translateX}px, ${translateY}px) scale(${scale})`,
        transformOrigin: 'center center',
        opacity,
      }}
    >
      {/* Title / Address Bar */}
      <div
        style={{
          height: 44,
          backgroundColor: '#121216',
          borderBottom: `1px solid ${THEME.colors.border}`,
          display: 'flex',
          alignItems: 'center',
          padding: '0 16px',
          gap: 16,
          flexShrink: 0,
        }}
      >
        {/* Window controls */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <div style={{ width: 11, height: 11, borderRadius: '50%', backgroundColor: '#FF5F56' }} />
          <div style={{ width: 11, height: 11, borderRadius: '50%', backgroundColor: '#FFBD2E' }} />
          <div style={{ width: 11, height: 11, borderRadius: '50%', backgroundColor: '#27C93F' }} />
        </div>

        {/* URL Pill */}
        <div
          style={{
            flex: 1,
            maxWidth: 520,
            margin: '0 auto',
            height: 26,
            borderRadius: 6,
            backgroundColor: 'rgba(255, 255, 255, 0.05)',
            border: `1px solid ${THEME.colors.border}`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 8,
            fontFamily: THEME.typography.mono,
            fontSize: 11,
            color: THEME.colors.textMuted,
          }}
        >
          <span style={{ color: THEME.colors.green }}>🔒</span>
          <span>{url}</span>
        </div>

        {/* Right dummy controls */}
        <div style={{ width: 48, display: 'flex', justifyContent: 'flex-end', gap: 6, color: THEME.colors.textDim, fontSize: 13 }}>
          <span>↻</span>
          <span>⋮</span>
        </div>
      </div>

      {/* Viewport Content */}
      <div
        style={{
          flex: 1,
          overflow: 'hidden',
          position: 'relative',
          backgroundColor: THEME.colors.bg,
        }}
      >
        {children}
      </div>
    </div>
  );
};
