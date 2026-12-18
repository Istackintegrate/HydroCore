"use client";

import { useState } from "react";

import { Field, Input, Select } from "@/components/ui";
import { BANKS } from "@/lib/banks";

const OTHER = "__other__";

/** Pick a bank from a list. If it is not listed, choose "Other bank" and type its name. */
export function BankField({ label = "Bank", value, onChange }: { label?: string; value: string; onChange: (bank: string) => void }) {
  const custom = value !== "" && !BANKS.includes(value);
  const [other, setOther] = useState(custom);
  const showOther = other || custom;
  return (
    <>
      <Field label={label}>
        {(id) => (
          <Select id={id} value={showOther ? OTHER : value} onChange={(e) => {
            if (e.target.value === OTHER) { setOther(true); onChange(""); } else { setOther(false); onChange(e.target.value); }
          }}>
            <option value="">Choose a bank</option>
            {BANKS.map((b) => <option key={b} value={b}>{b}</option>)}
            <option value={OTHER}>My bank is not listed</option>
          </Select>
        )}
      </Field>
      {showOther ? (
        <Field label="Bank name" hint="Type the full name of the bank.">
          {(id, d) => <Input id={id} aria-describedby={d} maxLength={80} autoComplete="off" value={value} onChange={(e) => onChange(e.target.value)} />}
        </Field>
      ) : null}
    </>
  );
}
