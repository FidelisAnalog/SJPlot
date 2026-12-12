import { useMemo } from 'react';
import { ThemeProvider as MuiThemeProvider, createTheme, ScopedCssBaseline, GlobalStyles } from '@mui/material';
import { CacheProvider } from '@emotion/react';
import runtime from '../config/runtime.js';
import { createScopedCache, EMBED_RESET } from '../embed/scopeStyles.js';

/**
 * Dark only. The look follows Browser ABX, except the buttons and links: those take the site's
 * own colour, $btn-primary-color and $link-color in its Just the Docs scheme
 * (Documentation/_sass/color_schemes/myhifi-dark.scss).
 */
const SITE_BUTTON_AND_LINK = '#ff3341';

export const palette = {
  mode: 'dark',
  primary: { main: SITE_BUTTON_AND_LINK },
  secondary: { main: '#f57c00' },
  success: { light: '#66bb6a', main: '#43a047', dark: '#2e7d32' },
  error: { light: '#ef5350', main: '#e53935', dark: '#c62828' },
  background: { default: '#121212', paper: '#1e1e1e' },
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
