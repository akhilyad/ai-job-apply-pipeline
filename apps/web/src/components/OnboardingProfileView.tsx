"use client";

import React, { useState } from "react";
import { KeyRound, ShieldCheck, Upload } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface Props {
  token: string;
  profileData: any;
  baseCvs: any[];
  credentials: any[];
  qaList: any[];
  onRefresh: () => void;
  onPaywall: (msg: string) => void;
}

export function OnboardingProfileView({ token, profileData, baseCvs, credentials, qaList, onRefresh, onPaywall }: Props) {
  const [form, setForm] = useState<any>(profileData || {});
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [credForm, setCredForm] = useState({ portal_type: "workday", portal_domain: "", search_url: "", login_url: "", email: "", password: "" });
  const [newQa, setNewQa] = useState({ company_tenant: "global", question_text: "", answer: "" });

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setStatusMsg("");
    try {
      await apiFetch("/api/profile", { method: "PUT", body: JSON.stringify({ ...form, mark_onboarding_complete: true }) }, token);
      setStatusMsg("Screening profile saved.");
      onRefresh();
    } catch (err: any) {
      setStatusMsg(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleUploadCv = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("label", file.name.replace(/\.[^.]+$/, ""));
    fd.append("file", file);
    try {
      await apiFetch("/api/profile/cvs", { method: "POST", body: fd }, token);
      setStatusMsg(`Uploaded ${file.name}`);
      onRefresh();
    } catch (err: any) {
      if (err.code) onPaywall(err.message);
      else setStatusMsg(err.message);
    }
  };

  const handleSaveCred = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/profile/credentials", { method: "POST", body: JSON.stringify(credForm) }, token);
      setCredForm({ portal_type: "workday", portal_domain: "", search_url: "", login_url: "", email: "", password: "" });
      setStatusMsg("Portal credentials encrypted with AES-256-GCM.");
      onRefresh();
    } catch (err: any) {
      setStatusMsg(err.message);
    }
  };

  const handleAddQa = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/profile/qa", { method: "POST", body: JSON.stringify(newQa) }, token);
    setNewQa({ company_tenant: "global", question_text: "", answer: "" });
    onRefresh();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Onboarding & ATS Screening Profile</h1>
          <p className="text-sm text-slate-600">Configure your canonical profile, base CVs, and AES-256 encrypted portal credentials once.</p>
        </div>
        {statusMsg && <span className="rounded-lg bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-700">{statusMsg}</span>}
      </div>

      {/* Base CVs */}
      <div className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">Base CV Profiles</h2>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-800">
            <Upload className="h-4 w-4" /> Upload Base CV (PDF)
            <input type="file" accept=".pdf,.txt" className="hidden" onChange={handleUploadCv} />
          </label>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {baseCvs.length === 0 ? (
            <span className="text-sm text-slate-500">No base CV uploaded yet.</span>
          ) : (
            baseCvs.map((cv) => (
              <div key={cv.id} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700">
                {cv.label} ({cv.filename})
              </div>
            ))
          )}
        </div>
      </div>

      {/* Canonical Screening Form */}
      <form onSubmit={handleSaveProfile} className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <h2 className="text-base font-semibold text-slate-900">Core Candidate & Screening Fields</h2>
        <div className="grid gap-4 md:grid-cols-3">
          {[
            ["first_name", "First Name"],
            ["last_name", "Last Name"],
            ["email", "Email"],
            ["phone_country_code", "Phone Country Code"],
            ["phone_number", "Phone Number"],
            ["city", "City"],
            ["country", "Country"],
            ["nationality", "Nationality"],
            ["linkedin_url", "LinkedIn URL"],
            ["work_permit_status", "Work Permit Status"],
            ["work_permit_end_date", "Permit End Date"],
            ["requires_sponsorship", "Requires Sponsorship (Yes/No)"],
            ["notice_period", "Notice Period"],
            ["salary_expectation", "Salary Expectation"],
            ["travel_percentage", "Willingness to Travel (%)"],
          ].map(([key, label]) => (
            <label key={key} className="block text-xs font-medium text-slate-700">
              {label}
              <input
                value={form[key] || ""}
                onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none"
              />
            </label>
          ))}
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <label className="block text-xs font-medium text-slate-700">
            Skills (comma-separated)
            <input
              value={(form.skills || []).join(", ")}
              onChange={(e) => setForm({ ...form, skills: e.target.value.split(",").map((s: string) => s.trim()).filter(Boolean) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            Target Role Keywords (comma-separated)
            <input
              value={(form.target_keywords || []).join(", ")}
              onChange={(e) => setForm({ ...form, target_keywords: e.target.value.split(",").map((s: string) => s.trim()).filter(Boolean) })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
        </div>
        <button type="submit" disabled={saving} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800">
          {saving ? "Saving..." : "Save profile"}
        </button>
      </form>

      {/* AES-256 Credential Vault */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-emerald-600" />
          <h2 className="text-base font-semibold text-slate-900">Portal Credential Vault (AES-256-GCM Encrypted)</h2>
        </div>
        <form onSubmit={handleSaveCred} className="grid gap-3 md:grid-cols-5">
          <select
            value={credForm.portal_type}
            onChange={(e) => setCredForm({ ...credForm, portal_type: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="workday">Workday</option>
            <option value="linkedin">LinkedIn</option>
            <option value="tesla">Direct Portal</option>
          </select>
          <input
            placeholder="Domain (e.g. abb.wd3.myworkdayjobs.com)"
            value={credForm.portal_domain}
            onChange={(e) => setCredForm({ ...credForm, portal_domain: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            required
          />
          <input
            placeholder="Login Email"
            value={credForm.email}
            onChange={(e) => setCredForm({ ...credForm, email: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            required
          />
          <input
            type="password"
            placeholder="Password"
            value={credForm.password}
            onChange={(e) => setCredForm({ ...credForm, password: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            required
          />
          <button type="submit" className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800">
            <KeyRound className="h-4 w-4" /> Store Vault Key
          </button>
        </form>
        <div className="flex flex-wrap gap-2">
          {credentials.map((c) => (
            <span key={c.id} className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-800">
              {c.portal_type.toUpperCase()} · {c.portal_domain} ({c.encryption})
            </span>
          ))}
        </div>
      </div>

      {/* Persistent Q&A Store */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
        <h2 className="text-base font-semibold text-slate-900">Saved Screening Q&amp;A Rules ({qaList.length})</h2>
        <form onSubmit={handleAddQa} className="grid gap-2 md:grid-cols-4">
          <input
            placeholder="Scope (global or abb)"
            value={newQa.company_tenant}
            onChange={(e) => setNewQa({ ...newQa, company_tenant: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            placeholder="Question label"
            value={newQa.question_text}
            onChange={(e) => setNewQa({ ...newQa, question_text: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm md:col-span-2"
            required
          />
          <div className="flex gap-2">
            <input
              placeholder="Answer"
              value={newQa.answer}
              onChange={(e) => setNewQa({ ...newQa, answer: e.target.value })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              required
            />
            <button type="submit" className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white">Add</button>
          </div>
        </form>
        <div className="max-h-48 overflow-y-auto divide-y divide-slate-100 text-xs">
          {qaList.map((q) => (
            <div key={q.id} className="flex items-center justify-between py-2">
              <div><span className="font-mono font-semibold text-blue-700">[{q.company_tenant}]</span> {q.question_text}</div>
              <div className="font-semibold text-slate-900">{q.answer}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
