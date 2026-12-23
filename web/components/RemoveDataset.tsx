"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";

/** 從專案移除一個已上傳的檔案；第一次按會要求再按一次確認 */
export function RemoveDataset({ project, dataset, disabled }: { project: string; dataset: string; disabled: boolean }) {
  const router = useRouter();
  const [step, setStep] = useState<"idle" | "confirm" | "busy">("idle");
  const [err, setErr] = useState("");
  async function go() {
    if (step === "idle") return setStep("confirm");
    setStep("busy");
    const res = await fetch(`/api/projects/${project}/datasets?dataset=${dataset}`, { method: "DELETE" });
    if (!res.ok) setErr((await res.json().catch(() => ({}))).error || "移除失敗");
    setStep("idle");
    router.refresh();
  }
  return (
    <>
      <button className="btn g sm" onClick={go} onBlur={() => step === "confirm" && setStep("idle")} disabled={disabled || step === "busy"}>
        {step === "confirm" ? "再按一次確認移除" : "移除"}
      </button>
      {err && <span className="err small"> {err}</span>}
    </>
  );
}
