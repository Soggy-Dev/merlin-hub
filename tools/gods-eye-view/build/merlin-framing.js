/**
 * Local addition for MERLIN, not part of the upstream project.
 *
 * Lets MERLIN's pages on this computer, and no others, frame the full app, and
 * loads the script that hands a double Esc back to them. Every other rule of
 * the server's Content-Security-Policy stays as it is. The server also keeps
 * to its one port instead of moving to the next free one.
 */
export const MERLIN_ORIGINS = ['http://localhost:3000', 'http://localhost:3100'];

function isAppDocument(url) {
  const path = String(url || '/').split(/[?#]/)[0];
  return path === '/' || path === '/index.html';
}

export function merlinFramingPlugin() {
  return {
    name: 'merlin-framing',
    apply: 'serve',
    config: () => ({ server: { strictPort: true } }),
    transformIndexHtml: () => [
      { tag: 'script', attrs: { type: 'module', src: '/src/merlinReturn.js' }, injectTo: 'body' },
    ],
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        if (!isAppDocument(req.url)) return next();
        const setHeader = res.setHeader.bind(res);
        setHeader('Origin-Agent-Cluster', '?1'); // a process of its own, so that loading it does not hold up the hall
        res.setHeader = (name, value) => {
          const key = String(name).toLowerCase();
          if (key === 'x-frame-options') return res;
          if (key !== 'content-security-policy') return setHeader(name, value);
          return setHeader(
            name,
            String(value).replace(
              /frame-ancestors [^;]*/i,
              `frame-ancestors ${MERLIN_ORIGINS.join(' ')}`,
            ),
          );
        };
        next();
      });
    },
  };
}
