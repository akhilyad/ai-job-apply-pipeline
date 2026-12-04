"use client";

import React, { useState } from "react";
import { FileText, Play, Plus, Rocket, Sparkles } from "lucide-react";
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
  const [runningPipeline, setRunningPipeline] = useState(false);
  const [pipelineResult, setPipelineResult] = useState<any | null>(null);
  const [pipelineErr, setPipelineErr] = useState("");
  const [pipelineForm, setPipelineForm] = useState({
    portal_url: "",
    portal_type: "auto",
    location: "Germany",
    min_score: 40,
    limit: 10,
    auto_draft: true,
  });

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
  const [autoDraftManual, setAutoDraftManual] = useState(true);

  const handleRunPipeline = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunningPipeline(true);
    setPipelineErr("");
    setPipelineResult(null);
    try {
      const res: any = await apiFetch(
        "/api/jobs/run-pipeline",
        { method: "POST", body: JSON.stringify(pipelineForm) },
        token
      );
      setPipelineResult(res);
      onRefresh();
      if (res?.paywall_triggered && res?.paywall_message) {
        onPaywall(res.paywall_message);
      }
    } catch (err: any) {
      if (err?.code) onPaywall(err.message);
      else setPipelineErr(err?.message || "Pipeline execution failed.");
    } finally {
      setRunningPipeline(false);
    }
  };

  const handleDraftShortlisted = async () => {
    setPipelineErr("");
    try {
      const res: any = await apiFetch(
        "/api/jobs/draft-shortlisted",
        { method: "POST", body: JSON.stringify({ min_score: pipelineForm.min_score, limit: pipelineForm.limit }) },
        token
      );
      setPipelineResult((prev: any) => ({ ...(prev || {}), ...res }));
      onRefresh();
      if (res?.paywall_triggered && res?.paywall_message) {
        onPaywall(res.paywall_message);
      } else if ((res?.drafted ?? 0) > 0) {
        onSwitchTab("tailoring");
      }
    } catch (err: any) {
      if (err?.code) onPaywall(err.message);
      else setPipelineErr(err?.message || "Bulk drafting failed.");
    }
  };

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setIngesting(true);
    setPipelineErr("");
    try {
      const res: any = await apiFetch(
        "/api/jobs/ingest",
        {
          method: "POST",
          body: JSON.stringify({
            jobs: [newJob],
            auto_draft: autoDraftManual,
            min_score: pipelineForm.min_score,
          }),
        },
        token
      );
      setNewJob({ ...newJob, external_job_id: "", company: "", title: "", job_url: "", jd_text: "" });
      setPipelineResult(res);
      onRefresh();
      if (res?.paywall_triggered && res?.paywall_message) {
        onPaywall(res.paywall_message);
      }
    } catch (err: any) {
      if (err?.code) onPaywall(err.message);
      else setPipelineErr(err?.message || "Role ingestion failed.");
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
      if (err?.code) onPaywall(err.message);
    }
  };

  const handleQuickApply = async (jobId: string) => {
    try {
      const doc: any = await apiFetch("/api/tailoring/generate", { method: "POST", body: JSON.stringify({ job_id: jobId }) }, token);
      await apiFetch("/api/applications/queue", { method: "POST", body: JSON.stringify({ job_id: jobId, tailored_doc_id: doc.id }) }, token);
      onRefresh();
      onSwitchTab("queue");
    } catch (err: any) {
      if (err?.code) onPaywall(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Job Feed &amp; Match Shortlist</h1>
          <p className="text-sm text-slate-600">
            Scrapes Workday &amp; Direct portals (LinkedIn search eliminated), shortlists top matches, and automatically drafts tailored CVs &amp; Cover Letters.
          </p>
        </div>
        <button
          type="button"
          onClick={handleDraftShortlisted}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50"
        >
          <Sparkles className="h-4 w-4 text-emerald-600" /> Auto-Draft Shortlisted PDFs
        </button>
      </div>

      {/* Automated Non-LinkedIn Scrape -> Shortlist -> Draft Pipeline */}
      <form onSubmit={handleRunPipeline} className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="text-sm font-semibold text-slate-900">
            Automated Pipeline (Workday &amp; Direct Career Portals — No LinkedIn)
          </div>
          <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800">
            Scrape -&gt; Shortlist -&gt; Auto-Draft CV &amp; Cover Letter
          </span>
        </div>
        <div className="grid gap-3 md:grid-cols-4">
          <input
            placeholder="Portal URL (blank = saved Vault portals / ABB Workday)"
            value={pipelineForm.portal_url}
            onChange={(e) => setPipelineForm({ ...pipelineForm, portal_url: e.target.value })}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm md:col-span-2"
          />
          <input
            placeholder="Location (e.g. Germany)"
            value={pipelineForm.location}
            onChange={(e) => setPipelineForm({ ...pipelineForm, location: e.target.value })}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          />
          <div className="flex items-center gap-2">
            <input
              type="number"
              min={0}
              max={100}
              value={pipelineForm.min_score}
              onChange={(e) => setPipelineForm({ ...pipelineForm, min_score: Number(e.target.value) })}
              title="Minimum Match Score"
              className="w-24 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <span className="text-xs text-slate-600">Min %</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={pipelineForm.auto_draft}
              onChange={(e) => setPipelineForm({ ...pipelineForm, auto_draft: e.target.checked })}
              className="rounded border-slate-300"
            />
            Automatically draft Tailored CV &amp; Cover Letter PDFs after shortlisting
          </label>
          <button
            type="submit"
            disabled={runningPipeline}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
          >
            <Rocket className="h-4 w-4 text-emerald-400" />
            {runningPipeline ? "Scraping, Shortlisting & Drafting..." : "Run Pipeline"}
          </button>
        </div>

        {pipelineErr && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {pipelineErr}
          </div>
        )}

        {pipelineResult && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-white px-3.5 py-2.5 text-xs text-slate-700">
            <div>
              <strong>Pipeline complete:</strong> Scraped/Scored {pipelineResult.scraped ?? pipelineResult.ingested ?? 0} · Shortlisted{" "}
              <strong>{pipelineResult.shortlisted ?? 0}</strong> · Auto-Drafted{" "}
              <strong className="text-emerald-700">{pipelineResult.drafted ?? 0}</strong> CV + Cover Letter pair(s)
              {pipelineResult.skipped_linkedin > 0 && ` · Excluded LinkedIn (${pipelineResult.skipped_linkedin})`}
              {pipelineResult.portal_errors?.length > 0 && ` · Warnings: ${pipelineResult.portal_errors.join("; ")}`}
            </div>
            {(pipelineResult.drafted ?? 0) > 0 && (
              <button
                type="button"
                onClick={() => onSwitchTab("tailoring")}
                className="font-semibold text-blue-700 underline"
              >
                Open Tailoring Studio -&gt;
              </button>
            )}
          </div>
        )}
      </form>

      {/* Manual Role Entry */}
      <form onSubmit={handleIngest} className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
        <div className="text-sm font-semibold text-slate-900">Add Individual Workday / Direct Role</div>
        <div className="grid gap-3 md:grid-cols-5">
          <select
            value={newJob.portal_type}
            onChange={(e) => setNewJob({ ...newJob, portal_type: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="workday">Workday</option>
            <option value="tesla">Direct Portal</option>
          </select>
          <input placeholder="Job ID (e.g. JR5501)" value={newJob.external_job_id} onChange={(e) => setNewJob({ ...newJob, external_job_id: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input placeholder="Company (e.g. ABB)" value={newJob.company} onChange={(e) => setNewJob({ ...newJob, company: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input placeholder="Role Title" value={newJob.title} onChange={(e) => setNewJob({ ...newJob, title: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input placeholder="Job URL" value={newJob.job_url} onChange={(e) => setNewJob({ ...newJob, job_url: e.target.value })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
        </div>
        <textarea placeholder="Paste Job Description for match scoring and CV + Cover Letter tailoring..." value={newJob.jd_text} onChange={(e) => setNewJob({ ...newJob, jd_text: e.target.value })} rows={2} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="inline-flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={autoDraftManual}
              onChange={(e) => setAutoDraftManual(e.target.checked)}
              className="rounded border-slate-300"
            />
            Auto-draft CV &amp; Cover Letter if shortlisted
          </label>
          <button type="submit" disabled={ingesting} className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800">
            <Plus className="h-4 w-4" /> Score &amp; Add Role
          </button>
        </div>
      </form>

      <div className="space-y-3">
        {jobs.map((job) => (
          <div key={job.id} className="flex flex-col justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 md:flex-row md:items-center">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs font-semibold text-slate-500">{job.external_job_id}</span>
                <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700">Match {job.match_score}%</span>
                {job.selected && (
                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">Shortlisted</span>
                )}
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
