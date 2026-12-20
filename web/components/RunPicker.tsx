"use client";
import { usePathname, useRouter } from "next/navigation";

/** 選擇要檢視哪一次分析結果（雲端執行或原型示範結果） */
export function RunPicker({ sets, cur }: { sets: { id: string; label: string }[]; cur: string }) {
  const router = useRouter();
  const path = usePathname();
  return (
    <label className="small" style={{ display: "flex", gap: 8, alignItems: "center" }}>
      分析結果版本
      <select value={cur} onChange={(e) => router.push(`${path}?run=${encodeURIComponent(e.target.value)}`)}
        style={{ minHeight: 38, borderRadius: 8, border: "1px solid var(--line)", background: "var(--card)", padding: "0 10px" }}>
        {sets.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
      </select>
    </label>
  );
}
