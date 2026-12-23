import { notFound } from "next/navigation";
import { ProjectNav } from "@/components/ProjectNav";
import { getProject } from "@/lib/projects";
import { requireSignIn } from "@/lib/session";

export default async function ProjectLayout({ children, params }: { children: React.ReactNode; params: Promise<{ id: string }> }) {
  await requireSignIn();
  const p = await getProject((await params).id);
  if (!p) notFound();
  return (
    <main className="wrap">
      <div className="head" style={{ marginBottom: 14 }}>
        <div>
          <h1>{p.name}</h1>
          <p>作物：{p.crop}{p.description ? `　｜　${p.description}` : ""}</p>
        </div>
      </div>
      <ProjectNav id={p.project_id} />
      {children}
    </main>
  );
}
