"use client";

import React from "react";
import { Download, Play } from "lucide-react";
import { API_BASE, apiFetch } from "@/lib/api";

interface Props {
  token: string;
  docs: any[];
  onRefresh: () => void;
  onPaywall: (msg: string) => void;
  onSwitchTab: (tab: string) => void;
}

export function TailoringStudioView({ token, docs, onRefresh, onPaywall, onSwitchTab }: Props) {
  const handleQueue = async (doc: any) => {
    try {
      await apiFetch("/api/applications/queue", { method: "POST", body: JSON.stringify({ job_id: doc.job_id, tailored_doc_id: doc.id }) }, token);
      onRefresh();
      onSwitchTab("queue");
    } catch (err: any) {
      if (err.code) onPaywall(err.message);
    }
  };

  const handleDownload = async (urlPath: string, filename: string) => {
    const res = await fetch(`${API_BASE}${urlPath}`, { headers: { Authorization: `Bearer ${token}` } });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank");
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Tailoring Studio</h1>
        <p className="text-sm text-slate-600">Side-by-side tailored CV and cover letter PDFs generated per Job ID.</p>
      </div>
      <div className="space-y-4">
        {docs.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
            Select a role in Job Feed &amp; Shortlist to generate a tailored CV and cover letter.
          </div>
        ) : (
          docs.map((doc) => (
            <div key={doc.id} className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="font-mono text-xs text-slate-500">{doc.external_job_id} · {doc.cv_pages} page(s)</div>
                  <div className="text-base font-bold text-slate-900">{doc.role} — {doc.company}</div>
                  <p className="text-xs text-slate-600">{doc.tailored_summary}</p>
                </div>
                <div className="flex items-center gap-2">
                  <button onClick={() => handleDownload(doc.cv_download_url, `CV_${doc.external_job_id}.pdf`)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50">
                    <Download className="h-4 w-4" /> CV PDF
                  </button>
                  <button onClick={() => handleDownload(doc.cover_letter_download_url, `Cover_Letter_${doc.external_job_id}.pdf`)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50">
                    <Download className="h-4 w-4" /> Cover Letter
                  </button>
                  <button onClick={() => handleQueue(doc)} className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-800">
                    <Play className="h-4 w-4" /> Queue Auto-Apply
                  </button>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
