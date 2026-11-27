"use client";

import React, { useState } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface Props {
  token: string;
  applications: any[];
  onRefresh: () => void;
}

export function AutoApplyQueueView({ token, applications, onRefresh }: Props) {
  const [activePromptApp, setActivePromptApp] = useState<any | null>(null);
  const [answerText, setAnswerText] = useState("");
  const [saveScope, setSaveScope] = useState<"company" | "global">("company");

  const handleResume = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activePromptApp) return;
    await apiFetch(
      `/api/applications/${activePromptApp.id}/resume`,
      { method: "POST", body: JSON.stringify({ answer: answerText, save_scope: saveScope }) },
      token
    );
    setActivePromptApp(null);
    setAnswerText("");
    onRefresh();
  };

  const badgeClass = (st: string) => {
    if (st === "Submitted") return "bg-emerald-50 text-emerald-700 border-emerald-200";
    if (st === "Needs Input") return "bg-amber-50 text-amber-800 border-amber-200";
    if (st === "Failed") return "bg-red-50 text-red-700 border-red-200";
    return "bg-blue-50 text-blue-700 border-blue-200";
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Auto-Apply Worker Queue</h1>
          <p className="text-sm text-slate-600">Real-time execution across isolated per-user browser contexts.</p>
        </div>
        <button onClick={onRefresh} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      <div className="space-y-3">
        {applications.map((app) => (
          <div key={app.id} className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="font-mono text-xs text-slate-500">{app.external_job_id} · {app.portal} · {app.queue_tier}</div>
                <div className="text-base font-bold text-slate-900">{app.role} — {app.company}</div>
              </div>
              <div className="flex items-center gap-2">
                <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${badgeClass(app.status)}`}>{app.status}</span>
                {app.status === "Needs Input" && app.pending_question && (
                  <button
                    onClick={() => setActivePromptApp(app)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
                  >
                    <AlertCircle className="h-4 w-4" /> Answer &amp; Resume
                  </button>
                )}
              </div>
            </div>
            {app.step_logs && app.step_logs.length > 0 && (
              <div className="rounded-lg bg-slate-50 p-3 font-mono text-xs text-slate-600 space-y-1">
                {app.step_logs.map((log: any, i: number) => (
                  <div key={i}>[{log.ts?.slice(11, 19)}] {log.msg}</div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      {activePromptApp && activePromptApp.pending_question && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <form onSubmit={handleResume} className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Portal Question Requires Input</h3>
            <p className="text-sm text-slate-700">{activePromptApp.pending_question.question_text}</p>
            <input
              value={answerText}
              onChange={(e) => setAnswerText(e.target.value)}
              placeholder="Enter your answer..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              required
            />
            <select value={saveScope} onChange={(e) => setSaveScope(e.target.value as any)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
              <option value="company">Save for {activePromptApp.company} only</option>
              <option value="global">Save globally across all portals</option>
            </select>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setActivePromptApp(null)} className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-semibold">Cancel</button>
              <button type="submit" className="rounded-lg bg-blue-700 px-4 py-2 text-xs font-semibold text-white">Save &amp; Resume</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
