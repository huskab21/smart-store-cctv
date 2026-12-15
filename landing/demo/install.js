// Install as an app: Chrome and Edge (Windows, Android) offer it once a service worker and a manifest are there.
// Kept apart from main.js so the demo runs the same when this fails or the browser has no support.

/** @typedef {Event & {prompt: () => Promise<void>, userChoice: Promise<{outcome: 'accepted'|'dismissed'}>}} InstallPromptEvent */

const button = /** @type {HTMLButtonElement | null} */ (document.getElementById('install'));
/** @type {InstallPromptEvent | null} */
let offer = null;

if ('serviceWorker' in navigator) {
  // /sw.js can cover /demo/ and /shelf/; a plain static server only has ./sw.js next to this file.
  navigator.serviceWorker
    .register('/sw.js')
    .catch(() => navigator.serviceWorker.register(new URL('sw.js', import.meta.url)))
    .catch(() => {});
}

window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault(); // show our own button instead of the browser's banner
  offer = /** @type {InstallPromptEvent} */ (event);
  if (button) button.hidden = false;
});

button?.addEventListener('click', async () => {
  if (!offer) return;
  await offer.prompt();
  await offer.userChoice;
  offer = null;
  button.hidden = true;
});

window.addEventListener('appinstalled', () => {
  if (button) button.hidden = true;
});
