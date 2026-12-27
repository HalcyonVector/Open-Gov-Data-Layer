import { defineTheme } from '@astryxdesign/core/theme';
import { neutralTheme } from '@astryxdesign/theme-neutral';

/**
 * A shop in which everything on the shelves has been recalled: painted walls, cream shelf boards,
 * yellow shelf tags and hanging aisle signs in fat show-card lettering.
 */
export const noticeTheme = defineTheme({
  name: 'notice',
  extends: neutralTheme,
  typography: {
    scale: { base: 17, ratio: 1.15 },
    body: { family: 'Gabarito Variable', fallbacks: 'ui-rounded, system-ui, sans-serif' },
    heading: { family: 'Bagel Fat One', fallbacks: 'ui-rounded, system-ui, sans-serif' },
  },
  tokens: {
    '--color-background-body': '#0b6557',
    '--color-background-surface': '#fff8e6',
    '--color-background-card': '#fff8e6',
    '--color-background-popover': '#fff8e6',
    '--color-background-muted': '#f3e6c4',
    '--color-text-primary': '#2a1710',
    '--color-text-secondary': '#6a5245',
    '--color-text-accent': '#2a1710',
    '--color-accent': '#2a1710',
    '--color-on-accent': '#fff8e6',
    '--color-border': '#dccba2',
    '--color-border-emphasized': '#8d7766',
    '--radius-inner': '4px',
    '--radius-element': '6px',
    '--radius-container': '10px',
  },
  localTokens: {
    '--sign': '#d42f1f',
    '--tag': '#ffd02e',
    '--paper': '#fffdf6',
    '--old-ink': '#cf2a1e',
    '--new-ink': '#1d47cf',
    '--paint-all': '#0b6557',
    '--paint-fire': '#a34408',
    '--paint-swallow': '#7a2a72',
    '--paint-choke': '#1f55a8',
    '--paint-fall': '#4d6b14',
    '--paint-drown': '#0f6c8c',
    '--paint-cut': '#a3264e',
    '--paint-other': '#5c4a3d',
  },
});
