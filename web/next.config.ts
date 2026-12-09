import type { NextConfig } from "next";

// Locally, /api/* is proxied to the FastAPI server. On Vercel, the project's `services`
// routing sends /api/* to the API service before it reaches Next.js (ADR-0002).
const apiOrigin = process.env.API_ORIGIN ?? (process.env.NODE_ENV === "development" ? "http://localhost:8000" : undefined);

const nextConfig: NextConfig = {
  // Self-contained server for the Docker image (web/Dockerfile).
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return apiOrigin ? [{ source: "/api/:path*", destination: `${apiOrigin}/api/:path*` }] : [];
  },
};

export default nextConfig;
