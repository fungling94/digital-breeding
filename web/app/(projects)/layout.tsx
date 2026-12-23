import Link from "next/link";
import { requireSignIn } from "@/lib/session";

export const dynamic = "force-dynamic";

export default async function ProjectsLayout({ children }: { children: React.ReactNode }) {
  await requireSignIn();
  return (
    <>
      <header id="top">
        <div id="bar" className="wrap">
          <Link id="brand" href="/projects">
            <svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true"><path fill="#f2c230" d="M12 2c3 3 4 6 4 9s-1.5 6-4 9c-2.5-3-4-6-4-9s1-6 4-9z"/><path fill="#4f9d47" d="M12 22c-4-1-7-4-8-8 3 0 6 2 8 5 2-3 5-5 8-5-1 4-4 7-8 8z"/></svg>
            數位育種平台
          </Link>
          <div className="right">
            <Link href="/projects">所有專案</Link>
            <form action="/logout" method="post"><button type="submit">登出</button></form>
          </div>
        </div>
      </header>
      {children}
    </>
  );
}
