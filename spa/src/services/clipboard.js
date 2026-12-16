/**
 * Copy an image to the clipboard. `blob` may be a Promise: Safari needs the ClipboardItem made at once.
 * The kind on an error it rejects with is for usage tracking.
 */
export async function copyImage(blob) {
  if (!navigator.clipboard || !navigator.clipboard.write || typeof ClipboardItem === 'undefined') {
    throw Object.assign(new Error('Clipboard API not supported in this browser. Try using the download button instead.'), { kind: 'copy_not_supported' });
  }
  try {
    await navigator.clipboard.write([new ClipboardItem({ 'image/png': Promise.resolve(blob) })]);
  } catch {
    throw Object.assign(new Error('Failed to copy image to clipboard. Try the download button instead.'), { kind: 'copy_failed' });
  }
}

export function downloadUrl(href, fileName) {
  const link = document.createElement('a');
  link.href = href;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

export function downloadBlob(blob, fileName) {
  const url = URL.createObjectURL(blob);
  downloadUrl(url, fileName);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
