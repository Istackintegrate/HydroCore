"use client";

import { useRef, useState } from "react";

import { Button } from "@/components/ui";
import { shrinkImage } from "@/lib/image";

/** Choose a company logo from the device. The picture is shrunk here and handed back as a data URL. */
export function LogoPicker({ value, onChange }: { value: string | null; onChange: (logo: string | null) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <div>
      <p className="block text-sm font-medium text-slate-700">Company logo (optional)</p>
      <div className="mt-1 flex items-center gap-4">
        <div className="grid h-20 w-20 shrink-0 place-items-center overflow-hidden rounded-xl bg-slate-50 ring-1 ring-slate-200">
          {value ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={value} alt="Your logo" className="h-full w-full object-contain" />
          ) : (
            <span className="px-2 text-center text-xs text-slate-500">No logo yet</span>
          )}
        </div>
        <div className="space-y-1">
          <input
            ref={input}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            className="sr-only"
            aria-label="Choose your company logo"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (!f) return;
              setError(null);
              try { onChange(await shrinkImage(f, 130_000)); } catch (err) { setError(err instanceof Error ? err.message : "Could not use that picture."); }
            }}
          />
          <div className="flex gap-2">
            <Button type="button" variant="secondary" onClick={() => input.current?.click()}>{value ? "Change logo" : "Upload logo"}</Button>
            {value ? <Button type="button" variant="ghost" onClick={() => onChange(null)}>Remove</Button> : null}
          </div>
          <p className="text-xs text-slate-500">PNG, JPEG or WebP. It will show on your dashboard and invoices once you are approved.</p>
          {error ? <p role="alert" className="text-xs text-red-600">{error}</p> : null}
        </div>
      </div>
    </div>
  );
}
