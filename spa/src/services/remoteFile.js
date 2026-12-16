/**
 * Loading the first file from a link: ?file=<address> on the host page's address.
 */

/** The address given in ?file=, or null. A "dl" split off an unencoded Dropbox link is put back. */
export function fileUrlFromAddress() {
  const params = new URLSearchParams(window.location.search);
  let fileUrl = params.get('file');
  const dl = params.get('dl');
  if (fileUrl && dl !== null && fileUrl.includes('dropbox.com')) fileUrl = `${fileUrl}&dl=${dl}`;
  return fileUrl || null;
}

/** Remove "file" and "dl" from the address bar, so a refresh does not load the file again. */
export function clearFileFromAddress() {
  const url = new URL(window.location);
  url.searchParams.delete('file');
  url.searchParams.delete('dl');
  window.history.replaceState({}, '', url);
}

const ONLY_WAV = 'Only WAV files are supported.\n\nFor measurement accuracy, this tool requires uncompressed WAV audio files.';

/**
 * Fetch a WAV file from an address.
 * @param {string} originalUrl
 * @returns {Promise<{name: string, bytes: Uint8Array}>} Rejects with an Error whose message is ready to show,
 *          and whose kind is for usage tracking: not_https, http_error, not_wav or blocked_or_network.
 */
export async function fetchWavFromUrl(originalUrl) {
  let fileUrl = originalUrl;
  try {
    // Dropbox links are pointed at its direct-download host, which allows the request.
    if (fileUrl.includes('dropbox.com/')) {
      fileUrl = fileUrl.replace('www.dropbox.com', 'dl.dropboxusercontent.com');
      fileUrl = fileUrl.replace('dropbox.com', 'dl.dropboxusercontent.com');
      fileUrl = fileUrl.replace(/[&?]dl=0/, '');
      fileUrl = fileUrl.replace(/[&?]dl=1/, '');
      fileUrl = fileUrl.replace(/[&?]raw=1/, '');
    }

    const response = await fetch(fileUrl);
    if (!response.ok) {
      throw Object.assign(new Error(`Failed to fetch file: ${response.status} ${response.statusText}`), { kind: 'http_error' });
    }

    // The name comes from the response header, or from the address.
    let name = 'audio.wav';
    const disposition = response.headers.get('Content-Disposition');
    if (disposition) {
      const matches = /filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/.exec(disposition);
      if (matches && matches[1]) name = matches[1].replace(/['"]/g, '');
    } else {
      const last = new URL(fileUrl).pathname.split('/').pop();
      if (last && last.includes('.')) name = last;
    }
    if (!name.toLowerCase().endsWith('.wav')) throw Object.assign(new Error(ONLY_WAV), { kind: 'not_wav' });

    return { name, bytes: new Uint8Array(await response.arrayBuffer()) };
  } catch (error) {
    let message = error.message;
    let kind = error.kind ?? 'blocked_or_network'; // the browser does not say which of the two it was
    let details = 'Please check the URL and try again, or upload a file directly.';
    if (originalUrl.startsWith('http://')) {
      message = 'HTTP URLs are not supported';
      kind = 'not_https';
      details = 'For security reasons, only HTTPS URLs can be loaded. Please use an HTTPS URL or upload the file directly.';
    } else if (/Failed to fetch|NetworkError|CORS|Load failed/.test(error.message)) {
      message = 'Unable to load file from URL';
      details = 'This could be due to:\n\n• Cross-origin restrictions (CORS) - server must allow requests\n• Invalid or expired HTTPS certificate\n• Network connectivity issues\n• File not found or moved\n\nFor Dropbox: Links are automatically converted to dl.dropboxusercontent.com\nFor Google Drive: May not work due to CORS restrictions\n\nOtherwise, please upload the file directly.';
    }
    throw Object.assign(new Error(`Failed to load file from URL:\n\n${message}\n\n${details}`), { kind });
  }
}
