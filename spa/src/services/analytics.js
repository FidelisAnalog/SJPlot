/**
 * Usage tracking: Google Analytics, SJPlot's own property (measurement ID G-NYV5VZ65CM).
 *
 * The page loads Google's tag itself, and only when it is on myhi.fi: a local copy, or a copy on
 * any other site, sends nothing. Which property the tag sends to is set in Google's interface,
 * not here. The tag is loaded the way Google's install snippet does since November 2026: gtm.js
 * with the tag's ID, and no gtag('config') call.
 *
 * A PROOF FOR NOW (phase 8): the tag, and one test event when the page is mounted, to show that
 * an event with fields reaches the property. The real events are not built yet.
 */

/** SJPlot's Google tag. */
const TAG_ID = 'GTM-PMCP5H7L';
const TAG_HOST = 'https://www.googletagmanager.com/';

let on = false;

/** As in Google's snippet. It must push the arguments object itself, not an array made from it. */
function gtag() {
  // eslint-disable-next-line prefer-rest-params
  window.dataLayer.push(arguments);
}

const onMyhifi = () => window.location.hostname === 'myhi.fi' || window.location.hostname.endsWith('.myhi.fi');

/**
 * Load Google's tag, once. Does nothing off myhi.fi. If the page already carries this tag (the
 * site's own layout may one day), it is used as it is and not loaded a second time: Google warns
 * that the same tag set up twice can double the data.
 */
export function startAnalytics() {
  if (on || !onMyhifi()) return;
  on = true;
  window.dataLayer = window.dataLayer || [];
  if (document.querySelector(`script[src^="${TAG_HOST}"][src*="id=${TAG_ID}"]`)) return;
  gtag('js', new Date());
  const script = document.createElement('script');
  script.async = true;
  script.src = `${TAG_HOST}gtm.js?id=${TAG_ID}`;
  document.head.appendChild(script);
}

/**
 * Send one event. Does nothing until startAnalytics() has run on myhi.fi.
 * @param {string} name Letters, digits and underscores, starting with a letter, 40 characters at most.
 * @param {object} [fields] 25 at most; names up to 40 characters, values up to 100.
 */
export function track(name, fields = {}) {
  if (on) gtag('event', name, fields);
}
