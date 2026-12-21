/**
 * Local addition for MERLIN, not part of the upstream project.
 *
 * One Esc belongs to this app (close a panel, stop tracking). Two in quick
 * succession ask the MERLIN page that frames it to take the viewer back.
 */
const ORIGINS = ['http://localhost:3000', 'http://localhost:3100'];
const parentOrigin = window.parent !== window ? location.ancestorOrigins?.[0] : null;

if (ORIGINS.includes(parentOrigin)) {
  window.parent.postMessage({ type: 'merlin:ready' }, parentOrigin);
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
