"use client";

import React from "react";
import { Check, Sparkles, X } from "lucide-react";

interface PaywallModalProps {
  open: boolean;
  reason?: string;
  currentTier: string;
  onClose: () => void;
  onSelectPlan: (productKey: "pro" | "max" | "topup") => void;
}

export function PaywallModal({ open, reason, currentTier, onClose, onSelectPlan }: PaywallModalProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
      <div className="w-full max-w-4xl rounded-xl border border-slate-200 bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between border-b border-slate-100 pb-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900">Upgrade your application capacity</h2>
            <p className="mt-1 text-sm text-slate-600">
              {reason || "Unlock automated Playwright submissions across Workday, LinkedIn, and direct portals."}
            </p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-6 grid gap-4 md:grid-cols-3">
          {/* Free */}
          <div className="rounded-xl border border-slate-200 p-5">
            <div className="text-sm font-semibold text-slate-500">Free</div>
            <div className="mt-2 text-3xl font-bold text-slate-900">$0<span className="text-sm font-normal text-slate-500">/mo</span></div>
            <ul className="mt-4 space-y-2 text-sm text-slate-600">
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-600" /> 1 base CV profile</li>
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-600" /> 15 matched jobs/day</li>
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-600" /> 3 trial tailored CV + letter PDFs</li>
            </ul>
            <div className="mt-6 rounded-lg bg-slate-100 py-2 text-center text-xs font-semibold text-slate-600">
              {currentTier === "free" ? "Current plan" : "Included"}
            </div>
          </div>

          {/* Pro */}
          <div className="rounded-xl border-2 border-blue-600 bg-blue-50/30 p-5">
            <div className="text-sm font-semibold text-blue-700">Pro</div>
            <div className="mt-2 text-3xl font-bold text-slate-900">$29<span className="text-sm font-normal text-slate-500">/mo</span></div>
            <ul className="mt-4 space-y-2 text-sm text-slate-700">
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-blue-600" /> Up to 3 base CV profiles</li>
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-blue-600" /> Unlimited scraping & matching</li>
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-blue-600" /> 75 tailored CVs + letters/mo</li>
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-blue-600" /> 50 Playwright Auto-Apply runs/mo</li>
            </ul>
            <button
              onClick={() => onSelectPlan("pro")}
              className="mt-6 w-full rounded-lg bg-blue-700 py-2.5 text-sm font-semibold text-white hover:bg-blue-800"
            >
              Upgrade to Pro
            </button>
          </div>

          {/* Max */}
          <div className="rounded-xl border border-slate-900 bg-slate-900 p-5 text-white">
            <div className="flex items-center gap-1.5 text-sm font-semibold text-amber-400">
              <Sparkles className="h-4 w-4" /> Max
            </div>
            <div className="mt-2 text-3xl font-bold">$69<span className="text-sm font-normal text-slate-300">/mo</span></div>
            <ul className="mt-4 space-y-2 text-sm text-slate-200">
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-400" /> Unlimited base CV profiles</li>
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-400" /> 250 tailored CVs + letters/mo</li>
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-400" /> 200 Auto-Apply runs/mo</li>
              <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-400" /> Priority queue + residential proxy</li>
            </ul>
            <button
              onClick={() => onSelectPlan("max")}
              className="mt-6 w-full rounded-lg bg-white py-2.5 text-sm font-semibold text-slate-900 hover:bg-slate-100"
            >
              Upgrade to Max
            </button>
          </div>
        </div>

        {currentTier !== "free" && (
          <div className="mt-5 flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div>
              <div className="text-sm font-semibold text-slate-900">Need more credits mid-cycle?</div>
              <div className="text-xs text-slate-600">One-time top-up pack adds 50 Tailoring Credits + 40 Auto-Apply Credits.</div>
            </div>
            <button
              onClick={() => onSelectPlan("topup")}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-900 hover:bg-slate-100"
            >
              Buy Top-Up ($15)
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
