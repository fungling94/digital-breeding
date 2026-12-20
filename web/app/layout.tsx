import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "數位育種平台（模擬上線）",
  description: "基因組預測與 G×E 全面篩選平台。示範資料：美國玉米 G2F 公開資料。",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-Hant">
      <body>{children}</body>
    </html>
  );
}
