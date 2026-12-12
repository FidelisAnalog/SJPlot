/**
 * Style isolation. The app lives inside one element of the myhi.fi page, so two things must hold:
 *
 *  1. The app's rules beat the page's rules. Every rule the app generates is prefixed with the id of
 *     the mount's wrapper ("#sjplot-embed .css-abc"), which outranks any class or tag selector of the page.
 *  2. Page rules for bare tags ("h1 { ... }", "ul li::before { ... }") do not show through where the app
 *     sets nothing. EMBED_RESET rolls every element back to the browser's defaults. It ranks above the
 *     page's tag and class rules and below the app's own.
 */
import createCache from '@emotion/cache';
import { prefixer } from 'stylis';

/** Stylis plugin: put `scope` in front of every selector. */
export function scopePlugin(scope) {
  const prefix = `${scope} `;
  return (element) => {
    if (element.type !== 'rule') return;
    // The steps of an @keyframes block ("from", "50%") are rules too, but they are not selectors.
    if (element.parent?.type === '@keyframes' || element.root?.type === '@keyframes') return;
    element.props = element.props.map((selector) => (selector.startsWith(prefix) ? selector : prefix + selector));
  };
}

/** An Emotion cache whose rules are scoped to `scope` and whose <style> tags go inside `container`. */
export function createScopedCache(scope, container) {
  return createCache({
    key: 'sj',
    container,
    stylisPlugins: [scopePlugin(scope), prefixer],
  });
}

/**
 * Browser defaults for everything in the mount, given to MUI's GlobalStyles (so it is scoped as well).
 *
 * Left out on purpose:
 *  - <svg> and what is inside it: "revert" would also discard presentation attributes such as fill="...".
 *  - Plotly's charts: Plotly styles them with its own plain class rules, which this would outrank.
 */
const UNTOUCHED = ':where(svg, svg *, .js-plotly-plot, .js-plotly-plot *)';
export const EMBED_RESET = {
  [`*:not(${UNTOUCHED}), *:not(${UNTOUCHED})::before, *:not(${UNTOUCHED})::after`]: { all: 'revert' },
};
