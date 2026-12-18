"use client";

import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui";
import { copyText } from "@/lib/clipboard";

/** A Copy button that says "Copied" for a moment, or "Copy failed" if the browser refuses. */
export function CopyButton({ text, label = "Copy", className, plain }: { text: string; label?: string; className?: string; plain?: boolean }) {
  const [state, setState] = useState<"idle" | "done" | "failed">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  async function click() {
    setState((await copyText(text)) ? "done" : "failed");
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setState("idle"), 2000);
  }
  const shown = state === "done" ? "Copied" : state === "failed" ? "Copy failed" : label;
  const live = <span className="sr-only" role="status">{state === "done" ? "Copied to clipboard" : state === "failed" ? "Could not copy" : ""}</span>;
  return plain ? (
    <button type="button" onClick={click} className={className}>{shown}{live}</button>
  ) : (
    <Button type="button" variant="secondary" onClick={click} className={className}>{shown}{live}</Button>
  );
}
