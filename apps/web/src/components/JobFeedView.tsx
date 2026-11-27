"use client";

import React, { useState } from "react";
import { FileText, Play, Plus } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface Props {
  token: string;
  jobs: any[];
  onRefresh: () => void;
  onPaywall: (msg: string) => void;
  onSwitchTab: (tab: string) => void;
}

export function JobFeedView({ token, jobs, onRefresh, onPaywall, onSwitchTab }: Props) {
  const [ingesting, setIngesting] = useState(false);
  const [newJob, setNewJob] = useState({
    external_job_id: "",
    portal_type: "workday",
    portal_domain: "abb.wd3.myworkdayjobs.com",
    company: "",
    title: "",
    location: "Germany",
    job_url: "",
    jd_text: "",
  });

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setIngesting(true);
    try {
      await apiFetch("/api/jobs/ingest", { method: "POST", body: JSON.stringify({ jobs: [newJob] }) }, token);
      setNewJob({ ...newJob, external_job_id: "", company: "", title: "", job_url: "", jd_text: "" });
      onRefresh();
    } catch (err: any) {
      if (err.code) onPaywall(err.message);
    } finally {
      setIngesting(false);
    }
  };

  const handleTailor = async (jobId: string) => {
    try {
      await apiFetch("/api/tailoring/generate", { method: "POST", body: JSON.stringify({ job_id: jobId }) }, token);
      onRefresh();
      onSwitchTab("tailoring");
    } catch (err: any) {
      if (err.code) onPaywall(err.message);
    }
  };

  const handleQuickApply = async (jobId: string) => {
    try {
      const doc: any = await apiFetch("/api/tailoring/generate", { method: "POST", body: JSON.stringify({ job_id: jobId }) }, token);
      await apiFetch("/api/applications/queue", { method: "POST", body: JSON.stringify({ job_id: jobId, tailored_doc_id: doc.id }) }, token);
      onRefresh();
      onSwitchTab("queue");
    } catch (err: any) {
      if (err.code) onPaywall(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Job Feed &amp; Match Shortlist</h1>
        <p className="text-sm text-slate-600">Jobs scored against your uploaded CV and screening criteria.</p>
      </div>

      <form onSubmit={handleIngest} className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
        <div className="text-sm font-semibold text-slate-900">Add or Scrape Role into Match Feed</div>
        <div className="grid gap-3 md:grid-cols-4">
          <input placeholder="Job ID (e.g. JR5501)" value={newJob.external_job_id} onChange={(e) => setNewJob({ ...newJob, external_job_id: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input placeholder="Company (e.g. ABB)" value={newJob.company} onChange={(e) => setNewJob({ ...newJob, company: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input placeholder="Role Title" value={newJob.title} onChange={(e) => setNewJob({ ...newJob, title: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input placeholder="Job URL" value={newJob.job_url} onChange={(e) => setNewJob({ ...newJob, job_url: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
        </div>
        <textarea placeholder="Paste Job Description for match scoring and CV tailoring..." value={newJob.jd_text} onChange={(e) => setNewJob({ ...newJob, jd_text: e.target.value })} rows={2} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
        <button type="submit" disabled={ingesting} className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800">
          <Plus className="h-4 w-4" /> Score &amp; Add Role
        </button>
      </form>

      <div className="space-y-3">
        {jobs.map((job) => (
          <div key={job.id} className="flex flex-col justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 md:flex-row md:items-center">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs font-semibold text-slate-500">{job.external_job_id}</span>
                <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700">Match {job.match_score}%</span>
                <span className="text-xs text-slate-500">{job.portal_type} · {job.location}</span>
              </div>
              <div className="text-base font-bold text-slate-900">{job.title} — {job.company}</div>
              <div className="text-xs text-slate-600">{job.match_reasoning?.summary}</div>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <button onClick={() => handleTailor(job.id)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50">
                <FileText className="h-4 w-4" /> Tailor CV &amp; Letter
              </button>
              <button onClick={() => handleQuickApply(job.id)} className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-800">
                <Play className="h-4 w-4" /> Auto-Apply
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
