"use client";

import { useRef, useState, type FormEvent } from "react";

import { Badge, Button, Card, Input, PageHeader } from "@/components/ui";
import { ApiError, post } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

interface Answer { answer: string; mode: "ai" | "rules"; sources: Array<Record<string, unknown>>; note: string | null; generated_at: string }
interface Turn { q: string; a?: Answer; error?: string }

const EXAMPLES = ["How many bags did we produce today?", "Which customers owe us money?", "What should we reorder?", "Which batches are waiting for quality approval?"];

export default function AssistantPage() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [q, setQ] = useState("");
  const [pending, setPending] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  async function ask(text: string) {
    const question = text.trim();
    if (question.length < 3 || pending) return;
    setPending(true);
    setQ("");
    setTurns((t) => [...t, { q: question }]);
    try {
      const a = await post<Answer>("assistant/ask", { question });
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x)));
    } catch (e) {
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, error: e instanceof ApiError ? e.message : "The assistant could not answer." } : x)));
    } finally {
      setPending(false);
      setTimeout(() => end.current?.scrollIntoView({ behavior: "smooth" }), 50);
    }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); void ask(q); };

  return (
    <>
      <PageHeader title="AI assistant" subtitle="Ask about production, stock, sales and debts. Answers use only data your role is allowed to see, and each one lists its sources." />
      <Card>
        <div className="space-y-4" aria-live="polite">
          {turns.length === 0 ? (
            <div><p className="mb-2 text-sm text-slate-600">Try one of these:</p><div className="flex flex-wrap gap-2">{EXAMPLES.map((e) => <Button key={e} variant="secondary" onClick={() => ask(e)}>{e}</Button>)}</div></div>
          ) : turns.map((t, i) => (
            <div key={i} className="space-y-2">
              <p className="ml-auto max-w-xl rounded-lg bg-brand-600 px-3 py-2 text-sm text-white">{t.q}</p>
              {t.error ? <p role="alert" className="max-w-xl rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{t.error}</p> : t.a ? (
                <div className="max-w-2xl rounded-lg bg-slate-100 px-3 py-2 text-sm text-slate-800">
                  <p className="whitespace-pre-wrap">{t.a.answer}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <Badge tone={t.a.mode === "ai" ? "blue" : "slate"}>{t.a.mode === "ai" ? "AI answer" : "Built-in rules"}</Badge><span>{formatDateTime(t.a.generated_at)}</span>
                    {t.a.note ? <span>{t.a.note}</span> : null}
                  </div>
                  {t.a.sources.length ? <details className="mt-2"><summary className="cursor-pointer text-xs text-slate-600">Sources ({t.a.sources.length})</summary><pre className="mt-1 max-h-48 overflow-auto rounded bg-white p-2 text-xs">{JSON.stringify(t.a.sources, null, 2)}</pre></details> : null}
                </div>
              ) : <p className="text-sm text-slate-500">Thinking…</p>}
            </div>
          ))}
          <div ref={end} />
        </div>
        <form onSubmit={submit} className="mt-4 flex gap-2 border-t border-slate-100 pt-4">
          <Input aria-label="Your question" placeholder="Ask a question…" maxLength={500} value={q} onChange={(e) => setQ(e.target.value)} />
          <Button type="submit" disabled={pending || q.trim().length < 3}>{pending ? "Asking…" : "Ask"}</Button>
        </form>
      </Card>
    </>
  );
}
