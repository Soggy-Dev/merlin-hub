/**
 * Local addition for MERLIN, not part of the upstream project.
 *
 * One Esc belongs to this app (close a panel, stop tracking). Two in quick
 * succession ask the MERLIN page that frames it to take the viewer back.
 * It also tells that page when there is something to see, so that MERLIN can
 * keep its own transition going instead of showing this app's loading screen.
 */
const ORIGINS = ['http://localhost:3000', 'http://localhost:3100'];
const parentOrigin = window.parent !== window ? location.ancestorOrigins?.[0] : null;

if (ORIGINS.includes(parentOrigin)) {
  window.parent.postMessage({ type: 'merlin:ready' }, parentOrigin);
  const cover = document.getElementById('loading-screen');
  const seen = () => {
    const failed = cover?.querySelector('.loader-status')?.style.color; // main.js colours its error message
    if (cover && !failed && !cover.classList.contains('opening') && !cover.classList.contains('hidden')) return;
    watch.disconnect();
    window.parent.postMessage({ type: 'merlin:shown' }, parentOrigin);
  };
  const watch = new MutationObserver(seen);
  if (cover) watch.observe(cover, { attributes: true, subtree: true });
  seen();
  let last = -Infinity;
  window.addEventListener(
    'keydown',
    (event) => {
      if (event.key !== 'Escape' || event.repeat) return;
      if (event.timeStamp - last < 600) {
        last = -Infinity;
        window.parent.postMessage({ type: 'merlin:return' }, parentOrigin);
      } else last = event.timeStamp;
    },
    true,
  );
}
