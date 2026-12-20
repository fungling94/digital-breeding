import { GLOSSARY } from "@/lib/glossary";

/** 白話說明框：正文保持科學用語，這裡用淺白文字解釋 */
export function Explain({ title = "白話說明", children }: { title?: string; children: React.ReactNode }) {
  return (
    <aside className="explain">
      <b>{title}</b>
      <div>{children}</div>
    </aside>
  );
}

/** 名詞解釋列表 */
export function Terms({ keys }: { keys: (keyof typeof GLOSSARY)[] }) {
  return (
    <details className="terms">
      <summary>名詞解釋</summary>
      <dl>
        {keys.map((k) => (
          <div key={k}>
            <dt>{GLOSSARY[k].term}</dt>
            <dd>{GLOSSARY[k].plain}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
