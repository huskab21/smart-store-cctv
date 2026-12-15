import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The repo root has its own package.json (forwards `npm run dev`), so pin the app root to landing/.
  turbopack: { root: __dirname },
  // Keep /demo/ and /shelf/ with a trailing slash so their relative asset paths (style.css, main.js) resolve.
  trailingSlash: true,
  async rewrites() {
    return [
      { source: "/demo/", destination: "/demo/index.html" },
      { source: "/shelf/", destination: "/shelf/index.html" },
      // One service worker at the root so the installed app covers /demo/ and /shelf/ (see demo/sw.js).
      { source: "/sw.js", destination: "/demo/sw.js" },
    ];
  },
};

export default nextConfig;
