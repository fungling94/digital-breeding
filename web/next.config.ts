import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // 伺服器端套件不打包（postgres、google-auth-library 直接用 Node 版本）
  serverExternalPackages: ["postgres", "google-auth-library"],
};

export default nextConfig;
