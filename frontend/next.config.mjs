/** @type {import('next').NextConfig} */
const nextConfig = {
  distDir: process.env.MERLIN_DIST_DIR || ".next", // the launcher's build has its own folder, so a development server can run beside it
  reactStrictMode: true,
  devIndicators: false,
  allowedDevOrigins: ["127.0.0.1"], // with localhost, the only pages that may use the development server; other sites are refused
};
export default nextConfig;
