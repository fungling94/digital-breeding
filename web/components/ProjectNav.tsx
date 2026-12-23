"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

export function ProjectNav({ id }: { id: string }) {
  const path = usePathname(), base = `/projects/${id}`;
  const steps = [[base, "上傳資料"], [`${base}/analysis`, "選拔目標與分析"], [`${base}/results`, "分析結果"]];
  return (
    <nav className="tabs" aria-label="專案步驟">
      {steps.map(([href, label], i) => (
        <Link key={href} href={href} className={path === href ? "on" : ""} aria-current={path === href ? "page" : undefined}>{i + 1}. {label}</Link>
      ))}
    </nav>
  );
}
