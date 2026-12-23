import Link from "next/link";
import { redirect } from "next/navigation";
import { Explain } from "@/components/Explain";
import { dt } from "@/components/fmt";
import { createProject, listProjects } from "@/lib/projects";
import { requireSignIn } from "@/lib/session";
import { STATUS } from "@/lib/status";

async function create(form: FormData) {
  "use server";
  await requireSignIn();
  const r = await createProject(String(form.get("name") || ""), String(form.get("crop") || ""), String(form.get("description") || ""));
  redirect(r.id ? `/projects/${r.id}` : `/projects?e=${r.error}`);
}

export default async function ProjectsPage({ searchParams }: { searchParams: Promise<{ e?: string }> }) {
  const [{ e }, list] = await Promise.all([searchParams, listProjects()]);
  return (
    <main className="wrap">
      <div className="head">
        <div>
          <h1>育種專案</h1>
          <p>每個專案各自上傳資料、各自執行分析、各自保存結果。專案數量不限。</p>
        </div>
      </div>
      <Explain>
        一個作物或一個育種計畫開一個專案，例如「番茄 2026 春作」。專案之間完全分開：就算兩個專案用了一樣的品系代號，也不會混在一起。
      </Explain>

      <section className="grid2">
        <form action={create} className="card form">
          <h2>開新專案</h2>
          <label>專案名稱<input name="name" type="text" required maxLength={80} placeholder="例：番茄 2026 春作" /></label>
          <label>作物<input name="crop" type="text" required maxLength={60} placeholder="例：番茄" /></label>
          <label>說明（選填）<input name="description" type="text" maxLength={500} placeholder="例：抗病與高糖度選拔" /></label>
          {e === "dup" && <p className="err small">已經有同名的專案，請換一個名稱。</p>}
          {e === "name" && <p className="err small">請填寫專案名稱與作物。</p>}
          <button className="btn" type="submit">建立專案</button>
        </form>
        <div className="card">
          <h2>示範專案</h2>
          <p style={{ marginTop: 0 }}><b>玉米 G2F 公開資料</b></p>
          <p className="small mut">以美國玉米公開資料跑完整套流程的結果，供參考。示範資料不會用在您的專案裡。</p>
          <Link className="btn g" href="/">查看示範</Link>
        </div>
      </section>

      <section>
        <h2>我的專案（{list.length}）</h2>
        {list.length === 0 ? <p className="mut">還沒有專案。從上方建立第一個。</p> : (
          <div className="card scroll">
            <table>
              <thead><tr><th>專案</th><th>作物</th><th className="num">已上傳資料集</th><th>最近一次分析</th><th>建立時間</th><th></th></tr></thead>
              <tbody>
                {list.map((p) => (
                  <tr key={p.project_id}>
                    <td><Link href={`/projects/${p.project_id}`}><b>{p.name}</b></Link>{p.description && <div className="small mut">{p.description}</div>}</td>
                    <td>{p.crop}</td>
                    <td className="num">{p.n_datasets}</td>
                    <td>{p.last_status ? <><span className={`tag st-${p.last_status}`}>{STATUS[p.last_status]}</span> <span className="small mut">{dt(p.last_run_at)}</span></> : <span className="mut">尚未分析</span>}</td>
                    <td className="small">{dt(p.created_at)}</td>
                    <td><Link className="btn g sm" href={`/projects/${p.project_id}`}>開啟</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
