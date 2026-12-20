"use client";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

const STEPS = [
  { href: "/", label: "總覽" },
  { href: "/data", label: "資料準備與匯入驗證" },
  { href: "/environment", label: "環境資料" },
  { href: "/model", label: "建模與驗證" },
  { href: "/screening", label: "全面篩選" },
  { href: "/reports", label: "雲端執行與報告" },
];

export function Nav() {
  const path = usePathname();
  const sp = useSearchParams();
  const run = sp.get("run");
  return (
    <nav id="steps" className="wrap" aria-label="平台步驟">
      {STEPS.map((s, i) => (
        <Link key={s.href} href={run ? `${s.href}?run=${encodeURIComponent(run)}` : s.href}
          className={path === s.href ? "on" : ""} aria-current={path === s.href ? "page" : undefined}>
          <b>{i}</b>
          <span>{s.label}</span>
        </Link>
      ))}
    </nav>
  );
}
