"use client";

import { useState } from "react";

import { Input } from "@/components/ui";

/** Password field with an eye button so people can check what they typed. */
export function PasswordInput(p: Omit<React.InputHTMLAttributes<HTMLInputElement>, "type">) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <Input {...p} type={show ? "text" : "password"} className="pr-12" />
      <button
        type="button"
        onClick={() => setShow((v) => !v)}
        aria-pressed={show}
        aria-label={show ? "Hide password" : "Show password"}
        className="absolute inset-y-0 right-0 flex items-center rounded-r-lg px-3 text-slate-500 hover:text-brand-700"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          {show ? (
            <>
              <path d="M17.9 17.9A10.1 10.1 0 0 1 12 20C5 20 1.5 12 1.5 12a18 18 0 0 1 4.6-5.9M9.9 4.2A9.6 9.6 0 0 1 12 4c7 0 10.5 8 10.5 8a18 18 0 0 1-2.2 3.4M1 1l22 22" />
              <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
            </>
          ) : (
            <>
              <path d="M1.5 12S5 4 12 4s10.5 8 10.5 8S19 20 12 20 1.5 12 1.5 12z" />
              <circle cx="12" cy="12" r="3" />
            </>
          )}
        </svg>
      </button>
    </div>
  );
}
