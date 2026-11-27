"use client";

import React, { useState } from "react";
import { Download } from "lucide-react";
import { API_BASE } from "@/lib/api";

interface Props {
  token: string;
  applications: any[];
}

export function ApplicationTrackerView({ token, applications }: Props) {
  const [filterStatus, setFilterStatus] = useState("");
  const filtered = filterStatus ? applications.filter((a) => a.status === filterStatus) : applications;

  const handleExportCsv = async () => {
    const res = await fetch(`${API_BASE}/api/applications/export/csv`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "applications_tracker.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleOpenPdf = async (urlPath: string) => {
    const res = await fetch(`${API_BASE}${urlPath}`, { headers: { Authorization: `Bearer ${token}` } });
    const blob = await res.blob();
    window.open(URL.createObjectURL(blob), "_blank");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Application Tracker</h1>
          <p className="text-sm text-slate-600">CRM log of submitted roles, tailored PDF archives, and timestamps.</p>
        </div>
        <div className="flex items-center gap-2">
          <select value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium">
            <option value="">All statuses</option>
            <option value="Submitted">Submitted</option>
            <option value="Needs Input">Needs Input</option>
            <option value="Queued">Queued</option>
            <option value="Failed">Failed</option>
          </select>
          <button onClick={handleExportCsv} className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800">
            <Download className="h-4 w-4" /> Export CSV
          </button>
        </div>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
            <tr>
              <th className="px-4 py-3">Job ID</th>
              <th className="px-4 py-3">Company</th>
              <th className="px-4 py-3">Role</th>
              <th className="px-4 py-3">Portal</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Documents</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.map((a) => (
              <tr key={a.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-mono text-xs">{a.external_job_id}</td>
                <td className="px-4 py-3 font-medium text-slate-900">{a.company}</td>
                <td className="px-4 py-3 text-slate-700">{a.role}</td>
                <td className="px-4 py-3 text-xs uppercase text-slate-500">{a.portal}</td>
                <td className="px-4 py-3 text-xs font-semibold">{a.status}</td>
                <td className="px-4 py-3 text-xs space-x-2">
                  {a.cv_url && <button onClick={() => handleOpenPdf(a.cv_url)} className="text-blue-700 underline">CV</button>}
                  {a.cover_letter_url && <button onClick={() => handleOpenPdf(a.cover_letter_url)} className="text-blue-700 underline">Cover Letter</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
