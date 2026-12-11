"use client";

import { useState, type FormEvent } from "react";

import { Button, Field, Input, Modal, Select } from "@/components/ui";
import { ApiError, fieldErrors } from "@/lib/api";
import { nairaToKobo } from "@/lib/format";

export type FieldDef = {
  name: string;
  label: string;
  type: "text" | "email" | "password" | "number" | "kobo" | "date" | "select" | "textarea";
  required?: boolean;
  options?: Array<{ value: string; label: string }>;
  hint?: string;
  placeholder?: string;
  initial?: string;
  min?: number;
  max?: number;
  /** For selects whose values are numeric ids: send a number, not a string. */
  asNumber?: boolean;
};

type Values = Record<string, string>;

/** Convert typed values into the JSON payload. Empty optional fields are omitted. Returns an error map when invalid. */
export function buildPayload(fields: FieldDef[], values: Values): { payload?: Record<string, unknown>; errors?: Record<string, string> } {
  const payload: Record<string, unknown> = {};
  const errors: Record<string, string> = {};
  for (const f of fields) {
    const raw = (values[f.name] ?? "").trim();
    if (raw === "") {
      if (f.required) errors[f.name] = "Required";
      continue;
    }
    if (f.type === "number") {
      const n = Number(raw);
      if (!Number.isInteger(n)) errors[f.name] = "Enter a whole number";
      else if (f.min !== undefined && n < f.min) errors[f.name] = `Must be at least ${f.min}`;
      else if (f.max !== undefined && n > f.max) errors[f.name] = `Must be at most ${f.max}`;
      else payload[f.name] = n;
    } else if (f.type === "select" && f.asNumber) {
      const n = Number(raw);
      if (!Number.isInteger(n)) errors[f.name] = "Invalid choice";
      else payload[f.name] = n;
    } else if (f.type === "kobo") {
      const k = nairaToKobo(raw);
      if (k === null) errors[f.name] = "Enter an amount like 1250.50";
      else payload[f.name] = k;
    } else {
      payload[f.name] = raw;
    }
  }
  return Object.keys(errors).length ? { errors } : { payload };
}

export function FormModal({
  title,
  fields,
  submitLabel = "Save",
  onClose,
  onSubmit,
  intro,
}: {
  title: string;
  fields: FieldDef[];
  submitLabel?: string;
  onClose: () => void;
  /** Receives the payload; throw to show the error. Resolve to close the dialog. */
  onSubmit: (payload: Record<string, unknown>) => Promise<unknown>;
  intro?: string;
}) {
  const [values, setValues] = useState<Values>(() => Object.fromEntries(fields.map((f) => [f.name, f.initial ?? ""])));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const built = buildPayload(fields, values);
    if (built.errors) {
      setErrors(built.errors);
      return;
    }
    setPending(true);
    setFormError(null);
    setErrors({});
    try {
      await onSubmit(built.payload!);
      onClose();
    } catch (err) {
      const fe = fieldErrors(err);
      setErrors(fe);
      setFormError(err instanceof ApiError ? (Object.keys(fe).length ? "Please fix the highlighted fields." : err.message) : "Something went wrong.");
    } finally {
      setPending(false);
    }
  }

  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {intro ? <p className="text-sm text-slate-600">{intro}</p> : null}
        {formError ? (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        {fields.map((f) => (
          <Field key={f.name} label={`${f.label}${f.required ? " *" : ""}`} error={errors[f.name]} hint={f.hint ?? (f.type === "kobo" ? "Amount in naira (₦)" : undefined)}>
            {(id, d) => {
              const common = { id, "aria-describedby": d, "aria-invalid": errors[f.name] ? true : undefined, value: values[f.name] ?? "", placeholder: f.placeholder };
              const set = (v: string) => setValues((s) => ({ ...s, [f.name]: v }));
              if (f.type === "select")
                return (
                  <Select {...common} onChange={(e) => set(e.target.value)}>
                    <option value="">{f.required ? "Select…" : "None"}</option>
                    {f.options?.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </Select>
                );
              if (f.type === "textarea")
                return <textarea {...common} rows={3} onChange={(e) => set(e.target.value)} className="block w-full rounded-md border-0 px-3 py-2 text-sm ring-1 ring-slate-300 focus:ring-2 focus:ring-brand-500" />;
              return <Input {...common} type={f.type === "kobo" ? "text" : f.type === "number" ? "text" : f.type} inputMode={f.type === "number" ? "numeric" : f.type === "kobo" ? "decimal" : undefined} autoComplete={f.type === "password" ? "new-password" : "off"} onChange={(e) => set(e.target.value)} />;
            }}
          </Field>
        ))}
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={pending}>
            {pending ? "Saving…" : submitLabel}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
