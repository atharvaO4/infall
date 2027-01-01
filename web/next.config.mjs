/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  webpack: (config) => {
    // pdfjs-dist has an optional Node-only "canvas" import that browsers never use.
    config.resolve.alias.canvas = false;
    return config;
  },
};

export default nextConfig;
