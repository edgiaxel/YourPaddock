import React from 'react';
import { THEME } from '../theme';

interface Props {
  activeTab?: 'overview' | 'news' | 'races' | 'ask' | 'settings';
  scale?: number;
}

export const TopNavIsland: React.FC<Props> = ({ activeTab = 'overview', scale = 1 }) => {
  const tabs = [
    { id: 'overview', label: 'Overview', icon: '⊞' },
    { id: 'news', label: 'News', icon: '📰' },
    { id: 'races', label: 'Races', icon: '🏆' },
    { id: 'ask', label: 'Ask Paddock', icon: '💬' },
    { id: 'settings', label: 'Settings', icon: '⚙' },
  ];

  return (
    <div
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 16,
        padding: '8px 18px',
        borderRadius: 9999,
        backgroundColor: 'rgba(20, 20, 24, 0.88)',
        backdropFilter: 'blur(16px)',
        border: `1px solid ${THEME.colors.border}`,
        boxShadow: '0 8px 32px rgba(0, 0, 0, 0.45)',
        transform: `scale(${scale})`,
        transformOrigin: 'center center',
      }}
    >
      {/* Brand logo */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, paddingRight: 12, borderRight: `1px solid ${THEME.colors.border}` }}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
          <path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1v18" stroke={THEME.colors.red} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/>
        </svg>
        <span
          style={{
            fontFamily: THEME.typography.headline,
            fontWeight: 800,
            fontSize: 13,
            letterSpacing: '0.08em',
            color: THEME.colors.textPrimary,
          }}
        >
          YOUR PADDOCK
        </span>
      </div>

      {/* Nav tabs */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
        {tabs.map((tab) => {
          const isActive = tab.id === activeTab;
          return (
            <div
              key={tab.id}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                padding: '6px 14px',
                borderRadius: 9999,
                fontSize: 13,
                fontWeight: isActive ? 600 : 500,
                color: isActive ? THEME.colors.textPrimary : THEME.colors.textMuted,
                backgroundColor: isActive ? 'rgba(225, 6, 0, 0.18)' : 'transparent',
                border: isActive ? `1px solid rgba(225, 6, 0, 0.5)` : '1px solid transparent',
              }}
            >
              <span style={{ fontSize: 13 }}>{tab.icon}</span>
              <span>{tab.label}</span>
            </div>
          );
        })}
      </div>

      {/* Theme toggle indicator */}
      <div
        style={{
          paddingLeft: 10,
          borderLeft: `1px solid ${THEME.colors.border}`,
          color: THEME.colors.textDim,
          fontSize: 14,
        }}
      >
        ☼
      </div>
    </div>
  );
};
