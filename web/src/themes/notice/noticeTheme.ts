import {defineTheme} from '@astryxdesign/core/theme';
import {neutralTheme} from '@astryxdesign/theme-neutral';

/**
 * A light table with two sheets on it. The old text is printed in red ink and the new text in blue,
 * so wherever the two agree the inks add up to black. Notices are set in Courier, as the 1999 press
 * releases were; the notes around them use Public Sans, the US government's own web typeface.
 */
export const noticeTheme = defineTheme({
  name: 'notice',
  extends: neutralTheme,
  typography: {
    scale: {base: 16, ratio: 1.15},
    body: {family: 'Public Sans Variable', fallbacks: 'ui-sans-serif, system-ui, sans-serif'},
    heading: {family: 'Public Sans Variable', fallbacks: 'ui-sans-serif, system-ui, sans-serif'},
  },
  tokens: {
    '--color-background-body': '#e6eeee',
    '--color-background-surface': '#fafdfc',
    '--color-background-card': '#fafdfc',
    '--color-background-popover': '#fafdfc',
    '--color-background-muted': '#d3dede',
    '--color-text-primary': '#1a1626',
    '--color-text-secondary': '#4b5160',
    '--color-text-accent': '#1a1626',
    '--color-accent': '#1a1626',
    '--color-on-accent': '#fafdfc',
    '--color-border': '#b9c6c7',
    '--color-border-emphasized': '#6d7a7e',
    '--radius-inner': '0px',
    '--radius-element': '0px',
    '--radius-container': '0px',
  },
  localTokens: {
    '--old-ink': '#cf2a1e',
    '--new-ink': '#1d47cf',
    '--glow': '#fbfffe',
  },
});
