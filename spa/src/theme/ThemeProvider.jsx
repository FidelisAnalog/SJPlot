import { useMemo } from 'react';
import { ThemeProvider as MuiThemeProvider, createTheme, ScopedCssBaseline, GlobalStyles } from '@mui/material';
import { CacheProvider } from '@emotion/react';
import runtime from '../config/runtime.js';
import { createScopedCache, EMBED_RESET } from '../embed/scopeStyles.js';

/**
 * Dark only. The colours are the site's own: its Just the Docs scheme, "myhifi-dark"
 * (Documentation/_sass/color_schemes/myhifi-dark.scss), with that theme's greys.
 */
export const SITE = {
  body: '#2c2f33',       // $body-background-color
  panel: '#23272a',      // $sidebar-color, also the header
  raised: '#302d36',     // $base-button-color, tables, the search box
  border: '#44434d',     // $border-color
  text: '#e6e1e8',       // $body-text-color
  textDim: '#959396',    // $grey-dk-000: secondary text
  heading: '#cc000e',    // $body-heading-color
  accent: '#ff3341',     // $link-color and $btn-primary-color
  accentSoft: '#dd6670', // $red-30
};

export const palette = {
  mode: 'dark',
  primary: { main: SITE.accent },
  secondary: { main: SITE.accentSoft },
  success: { light: '#66bb6a', main: '#43a047', dark: '#2e7d32' },
  error: { light: '#dd6670', main: '#bd0f0f', dark: '#760a0a' },
  background: { default: SITE.body, paper: SITE.panel },
  text: { primary: SITE.text, secondary: SITE.textDim },
  divider: SITE.border,
};

/** Menus, tooltips and other pop-ups are drawn inside the mount, not at the end of the host's <body>. */
const portalContainer = () => runtime.portalContainer;
/**
 * No <h1>-<h6> tags. The site sizes bare heading tags with !important, and no rule of ours can
 * outrank that. Headings are drawn as <div>s styled the same.
 */
const NO_HEADING_TAGS = {
  h1: 'div', h2: 'div', h3: 'div', h4: 'div', h5: 'div', h6: 'div',
  subtitle1: 'div', subtitle2: 'div',
  body1: 'p', body2: 'p', inherit: 'p',
};

export default function ThemeProvider({ children }) {
  const theme = useMemo(() => createTheme({
    palette,
    components: {
      MuiTypography: { defaultProps: { variantMapping: NO_HEADING_TAGS } },
      MuiPopper: { defaultProps: { container: portalContainer } },
      MuiPopover: { defaultProps: { container: portalContainer } },
      MuiModal: { defaultProps: { container: portalContainer } },
    },
  }), []);

  // The app's style rules are prefixed with the mount's id and kept inside the mount.
  const cache = useMemo(() => createScopedCache(runtime.scopeSelector, runtime.styleContainer), []);

  return (
    <CacheProvider value={cache}>
      <MuiThemeProvider theme={theme}>
        {/* The baseline (font, colours, background) goes on a wrapper instead of on <body>. */}
        <ScopedCssBaseline>
          <GlobalStyles styles={EMBED_RESET} />
          {children}
        </ScopedCssBaseline>
      </MuiThemeProvider>
    </CacheProvider>
  );
}
