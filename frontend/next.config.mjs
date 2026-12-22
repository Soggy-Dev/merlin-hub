/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  devIndicators: false,
  allowedDevOrigins: ["127.0.0.1"], // with localhost, the only pages that may use the development server; other sites are refused
};
export default nextConfig;
