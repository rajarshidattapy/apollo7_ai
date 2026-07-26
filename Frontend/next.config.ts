import type { NextConfig } from "next";
import path from "path";

const nextConfig: NextConfig = {
  // Monorepo / nested Frontend — keep file tracing rooted here for Vercel
  outputFileTracingRoot: path.join(__dirname),
};

export default nextConfig;
