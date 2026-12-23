import Link from "next/link";
import { Suspense } from "react";
import { Nav } from "@/components/Nav";
import { requireSignIn } from "@/lib/session";
import { DEMO_LABEL } from "@/lib/config";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  await requireSignIn();
  return (
    <>
      <header id="top">
        <div id="bar" className="wrap">
          <Link id="brand" href="/">
            <svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true"><path fill="#f2c230" d="M12 2c3 3 4 6 4 9s-1.5 6-4 9c-2.5-3-4-6-4-9s1-6 4-9z"/><path fill="#4f9d47" d="M12 22c-4-1-7-4-8-8 3 0 6 2 8 5 2-3 5-5 8-5-1 4-4 7-8 8z"/></svg>
            數位育種平台
          </Link>
          <span className="src">{DEMO_LABEL}</span>
          <div className="right">
            <Link href="/projects">所有專案</Link>
            <form action="/logout" method="post"><button type="submit">登出</button></form>
          </div>
        </div>
        <Suspense fallback={<div id="steps" className="wrap" />}>
          <Nav />
        </Suspense>
      </header>
      <main className="wrap">{children}</main>
      <footer className="wrap">
        資料來源：Genomes to Fields (G2F) Initiative 美國玉米公開資料（表型 2018–2021、環境共變量、PHG 437k SNP 基因型）。
        本網頁只負責資料輸入、結果呈現與報告下載；模型計算在 Google Cloud Run 執行，資料存於 Supabase。
      </footer>
    </>
  );
}
