/** @type {import('next').NextConfig} */
const nextConfig = {
  distDir: process.env.MERLIN_DIST_DIR || ".next", // the launcher's build has its own folder, so a development server can run beside it
  reactStrictMode: true,
  devIndicators: false,
  headers: async () => [{ source: "/:path*", headers: [{ key: "Origin-Agent-Cluster", value: "?1" }] }, { source: "/hall", headers: [{ key: "Cache-Control", value: "no-store" }] }], // no-store: the browser must not keep the hall in memory once it is left for light mode. Origin-Agent-Cluster: a process of its own, so God's Eye View loading inside the hall does not hold it up
  allowedDevOrigins: ["127.0.0.1"], // with localhost, the only pages that may use the development server; other sites are refused
};
export default nextConfig;
