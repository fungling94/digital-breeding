"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

/** 啟動雲端預測流程的按鈕；有流程在跑時每 20 秒自動更新頁面 */
export function RunTrigger({ busy, url = "/api/run", label = "以最新資料執行預測流程", eta = "30–60 分鐘", disabled = false, body }: {
  busy: boolean; url?: string; label?: string; eta?: string; disabled?: boolean; body?: Record<string, string>;
}) {
  const router = useRouter();
  const [state, setState] = useState<"idle" | "sending" | "done" | "error">("idle");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (!busy) return;
    const t = setInterval(() => router.refresh(), 20_000);
    return () => clearInterval(t);
  }, [busy, router]);

  async function start() {
    setState("sending");
    setMsg("");
    try {
      const res = await fetch(url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : { method: "POST" });
      const j = await res.json();
      if (!res.ok || !j.ok) throw new Error(j.error || `HTTP ${res.status}`);
      setState("done");
      setMsg(`已送出：${j.runId}。雲端容器啟動約需 1 分鐘，整個流程約 ${eta}。`);
      router.refresh();
    } catch (e) {
      setState("error");
      setMsg(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <div>
      <button className="btn" onClick={start} disabled={disabled || busy || state === "sending"}>
        {state === "sending" ? "送出中…" : busy ? "流程執行中" : label}
      </button>
      {msg && <p className={state === "error" ? "err small" : "small"}>{msg}</p>}
      {busy && <p className="note">頁面每 20 秒自動更新狀態。</p>}
    </div>
  );
}
