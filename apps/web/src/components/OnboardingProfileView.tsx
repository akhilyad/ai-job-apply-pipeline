"use client";

import React, { useEffect, useRef, useState } from "react";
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

const CORE_FIELDS: [string, string][] = [
  ["first_name", "First Name"],
  ["last_name", "Last Name"],
  ["email", "Email"],
  ["phone_country_code", "Phone Country Code"],
  ["phone_number", "Phone Number"],
  ["city", "City"],
  ["country", "Country"],
  ["nationality", "Nationality"],
  ["linkedin_url", "LinkedIn URL"],
  ["portfolio_url", "Portfolio / GitHub URL"],
  ["work_permit_status", "Work Permit Status"],
  ["work_permit_end_date", "Permit End Date"],
  ["requires_sponsorship", "Requires Sponsorship (Yes/No)"],
  ["notice_period", "Notice Period"],
  ["salary_expectation", "Salary Expectation"],
  ["travel_percentage", "Willingness to Travel (%)"],
  ["willing_to_relocate", "Willing to Relocate (Yes/No)"],
  ["postal_code", "Postal Code"],
];

export function OnboardingProfileView({ token, profileData, baseCvs, credentials, qaList, onRefresh, onPaywall }: Props) {
  const [form, setForm] = useState<any>(profileData || {});
  const dirtyRef = useRef(false);
  const [saving, setSaving] = useState(false);
  const [uploadingCv, setUploadingCv] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [statusKind, setStatusKind] = useState<"success" | "warning" | "error">("success");
  const [credForm, setCredForm] = useState({ portal_type: "workday", portal_domain: "", search_url: "", login_url: "", email: "", password: "" });
  const [newQa, setNewQa] = useState({ company_tenant: "global", question_text: "", answer: "" });

  useEffect(() => {
    if (!dirtyRef.current && profileData && Object.keys(profileData).length > 0) {
      setForm(profileData);
    }
  }, [profileData]);

  const updateField = (key: string, val: any) => {
    dirtyRef.current = true;
    setForm((prev: any) => ({ ...prev, [key]: val }));
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setStatusMsg("");
    try {
      await apiFetch("/api/profile", { method: "PUT", body: JSON.stringify({ ...form, mark_onboarding_complete: true }) }, token);
      dirtyRef.current = false;
      setStatusKind("success");
      setStatusMsg("Screening profile saved.");
      onRefresh();
    } catch (err: any) {
      setStatusKind("error");
      setStatusMsg(err?.message || "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  };

  const handleUploadCv = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const inputEl = e.target;
    const file = inputEl.files?.[0];
    if (!file) return;
    setUploadingCv(true);
    setStatusMsg("");
    const fd = new FormData();
    fd.append("label", file.name.replace(/\.[^.]+$/, ""));
    fd.append("file", file);
    try {
      const res: any = await apiFetch("/api/profile/cvs", { method: "POST", body: fd }, token);
      const parsed = res?.parsed_profile || {};
      const parsedEntries = Object.entries(parsed).filter(([, v]) => (Array.isArray(v) ? v.length > 0 : Boolean(v)));

      if (parsedEntries.length > 0) {
        dirtyRef.current = true;
        setForm((prev: any) => {
          const next = { ...prev };
          for (const [k, v] of parsedEntries) {
            if (Array.isArray(v)) {
              next[k] = v;
            } else if (!next[k] || k === "work_permit_status" || k === "notice_period" || k === "requires_sponsorship" || k === "travel_percentage" || k === "willing_to_relocate") {
              next[k] = v;
            }
          }
          return next;
        });
      }

      if ((res?.extracted_chars ?? 1) === 0) {
        setStatusKind("warning");
        setStatusMsg(`Uploaded ${file.name}, but no selectable text was found in the PDF. Fill fields below and click Save profile.`);
      } else if (parsedEntries.length > 0) {
        setStatusKind("success");
        setStatusMsg(`Uploaded ${file.name} and auto-filled ${parsedEntries.length} profile fields. Review below and click Save profile.`);
      } else {
        setStatusKind("warning");
        setStatusMsg(`Uploaded ${file.name}. Complete any missing fields below and click Save profile.`);
      }
      onRefresh();
    } catch (err: any) {
      if (err.code) onPaywall(err.message);
      else {
        setStatusKind("error");
        setStatusMsg(err?.message || "CV upload failed.");
      }
    } finally {
      setUploadingCv(false);
      inputEl.value = "";
    }
  };

  const handleSaveCred = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/profile/credentials", { method: "POST", body: JSON.stringify(credForm) }, token);
      setCredForm({ portal_type: "workday", portal_domain: "", search_url: "", login_url: "", email: "", password: "" });
      setStatusKind("success");
      setStatusMsg("Portal credentials encrypted with AES-256-GCM.");
      onRefresh();
    } catch (err: any) {
      setStatusKind("error");
      setStatusMsg(err?.message || "Failed to store credentials.");
    }
  };

  const handleAddQa = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/profile/qa", { method: "POST", body: JSON.stringify(newQa) }, token);
      setNewQa({ company_tenant: "global", question_text: "", answer: "" });
      onRefresh();
    } catch (err: any) {
      setStatusKind("error");
      setStatusMsg(err?.message || "Failed to save Q&A rule.");
    }
  };

  const badgeColors =
    statusKind === "error"
      ? "bg-red-50 text-red-700"
      : statusKind === "warning"
      ? "bg-amber-50 text-amber-800"
      : "bg-emerald-50 text-emerald-700";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Onboarding &amp; ATS Screening Profile</h1>
          <p className="text-sm text-slate-600">Upload your base CV to auto-fill screening fields, review them, and click Save profile.</p>
        </div>
        {statusMsg && <span className={`rounded-lg px-3 py-1.5 text-xs font-medium ${badgeColors}`}>{statusMsg}</span>}
      </div>

      {/* Base CVs */}
      <div className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">Base CV Profiles</h2>
          <label className={`inline-flex cursor-pointer items-center gap-2 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-800 ${uploadingCv ? "opacity-60 pointer-events-none" : ""}`}>
            <Upload className="h-4 w-4" /> {uploadingCv ? "Uploading & Parsing CV..." : "Upload Base CV (PDF)"}
            <input type="file" accept=".pdf,.txt" className="hidden" disabled={uploadingCv} onChange={handleUploadCv} />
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
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-900">Core Candidate &amp; Screening Fields</h2>
          {((form.experience_entries?.length || 0) > 0 || (form.education_entries?.length || 0) > 0 || (form.languages?.length || 0) > 0) && (
            <span className="text-xs text-slate-500">
              Parsed CV history: {form.experience_entries?.length || 0} roles · {form.education_entries?.length || 0} education · {form.languages?.length || 0} languages
            </span>
          )}
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {CORE_FIELDS.map(([key, label]) => (
            <label key={key} className="block text-xs font-medium text-slate-700">
              {label}
              <input
                value={form[key] || ""}
                onChange={(e) => updateField(key, e.target.value)}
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
              onChange={(e) => updateField("skills", e.target.value.split(",").map((s: string) => s.trim()).filter(Boolean))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-700">
            Target Role Keywords (comma-separated)
            <input
              value={(form.target_keywords || []).join(", ")}
              onChange={(e) => updateField("target_keywords", e.target.value.split(",").map((s: string) => s.trim()).filter(Boolean))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
        </div>
        <button type="submit" disabled={saving} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60">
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
