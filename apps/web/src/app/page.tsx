"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Briefcase, CreditCard, FileText, Layers, ListChecks, LogOut, Settings } from "lucide-react";
import { ApiError, apiFetch } from "@/lib/api";
import { ApplicationTrackerView } from "@/components/ApplicationTrackerView";
import { AutoApplyQueueView } from "@/components/AutoApplyQueueView";
import { JobFeedView } from "@/components/JobFeedView";
import { OnboardingProfileView } from "@/components/OnboardingProfileView";
import { OnyxLogo } from "@/components/OnyxLogo";
import { PaywallModal } from "@/components/PaywallModal";
import { TailoringStudioView } from "@/components/TailoringStudioView";

export default function HomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "signup">("signup");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [authErr, setAuthErr] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  const [dashErr, setDashErr] = useState("");

  const [tab, setTab] = useState("onboarding");
  const [entitlements, setEntitlements] = useState<any>(null);
  const [profileData, setProfileData] = useState<any>({});
  const [baseCvs, setBaseCvs] = useState<any[]>([]);
  const [credentials, setCredentials] = useState<any[]>([]);
  const [qaList, setQaList] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [docs, setDocs] = useState<any[]>([]);
  const [applications, setApplications] = useState<any[]>([]);

  const [paywallOpen, setPaywallOpen] = useState(false);
  const [paywallReason, setPaywallReason] = useState("");

  useEffect(() => {
    const saved = localStorage.getItem("ap_token");
    if (saved) setToken(saved);
  }, []);

  const refreshAll = useCallback(async () => {
    if (!token) return;
    setDashErr("");
    try {
      const [ent, prof, cvs, creds, qa, jobList, docList, appList] = await Promise.all([
        apiFetch("/api/billing/entitlements", {}, token),
        apiFetch<any>("/api/profile", {}, token),
        apiFetch<any[]>("/api/profile/cvs", {}, token),
        apiFetch<any[]>("/api/profile/credentials", {}, token),
        apiFetch<any[]>("/api/profile/qa", {}, token),
        apiFetch<any[]>("/api/jobs", {}, token),
        apiFetch<any[]>("/api/tailoring", {}, token),
        apiFetch<any[]>("/api/applications", {}, token),
      ]);
      setEntitlements(ent);
      setProfileData(prof.profile || {});
      setBaseCvs(cvs);
      setCredentials(creds);
      setQaList(qa);
      setJobs(jobList);
      setDocs(docList);
      setApplications(appList);
    } catch (err: any) {
      if (err instanceof ApiError && err.status === 401) {
        localStorage.removeItem("ap_token");
        setToken(null);
        setAuthErr("Session expired or invalid. Please sign in again.");
      } else {
        setDashErr(err?.message || "Failed to load dashboard data. Please retry.");
      }
    }
  }, [token]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const handleAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthErr("");
    setAuthLoading(true);
    try {
      const path = authMode === "signup" ? "/api/auth/signup" : "/api/auth/login";
      const res: any = await apiFetch(path, {
        method: "POST",
        body: JSON.stringify({ email, password, ...(authMode === "signup" ? { full_name: fullName } : {}) }),
      });
      localStorage.setItem("ap_token", res.access_token);
      if (res.entitlements) setEntitlements(res.entitlements);
      setToken(res.access_token);
    } catch (err: any) {
      setAuthErr(err?.message || "Authentication failed.");
    } finally {
      setAuthLoading(false);
    }
  };

  const handleCheckout = async (productKey: "pro" | "max" | "topup") => {
    if (!token) return;
    const res: any = await apiFetch("/api/billing/checkout", { method: "POST", body: JSON.stringify({ product_key: productKey }) }, token);
    if (res.checkout_url) window.open(res.checkout_url, "_blank");
    setPaywallOpen(false);
  };

  if (!token) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-4">
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
          <div className="mb-1">
            <OnyxLogo size={32} subtitle="Autonomous Career Engine" />
          </div>
          <p className="mt-2 text-sm text-slate-600">Automated job matching, PDF tailoring, and isolated Workday &amp; direct portal execution.</p>
          <div className="mt-6 flex gap-2 border-b border-slate-200 pb-2 text-sm font-semibold">
            <button type="button" onClick={() => { setAuthMode("signup"); setAuthErr(""); }} className={authMode === "signup" ? "text-blue-700" : "text-slate-400"}>Create account</button>
            <button type="button" onClick={() => { setAuthMode("login"); setAuthErr(""); }} className={authMode === "login" ? "text-blue-700" : "text-slate-400"}>Sign in</button>
          </div>
          <form onSubmit={handleAuth} className="mt-4 space-y-3">
            {authMode === "signup" && (
              <input placeholder="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
            )}
            <input type="email" placeholder="Work or personal email" value={email} onChange={(e) => setEmail(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
            <input type="password" placeholder="Password (min 8 chars)" value={password} onChange={(e) => setPassword(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
            {authErr && <div className="rounded-md bg-red-50 px-3 py-2 text-xs text-red-700">{authErr}</div>}
            <button type="submit" disabled={authLoading} className="w-full rounded-lg bg-blue-700 py-2.5 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
              {authLoading ? "Please wait..." : authMode === "signup" ? "Start Free Account (3 Tailored CVs)" : "Sign in"}
            </button>
          </form>
        </div>
      </main>
    );
  }

  const navItems = [
    { id: "onboarding", label: "Onboarding & Profile", icon: Settings },
    { id: "jobs", label: "Job Feed & Shortlist", icon: Briefcase },
    { id: "tailoring", label: "Tailoring Studio", icon: FileText },
    { id: "queue", label: "Auto-Apply Queue", icon: Layers },
    { id: "tracker", label: "Application Tracker", icon: ListChecks },
  ];

  return (
    <div className="flex min-h-screen bg-[#F8FAFC]">
      <aside className="w-60 shrink-0 border-r border-slate-200 bg-white p-4 flex flex-col justify-between">
        <div className="space-y-6">
          <div className="px-2">
            <OnyxLogo size={26} />
          </div>
          <nav className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium ${
                    tab === item.id ? "bg-blue-50 text-blue-700" : "text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  <Icon className="h-4 w-4" /> {item.label}
                </button>
              );
            })}
          </nav>
        </div>

        <button
          onClick={() => { localStorage.removeItem("ap_token"); setToken(null); }}
          className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold text-slate-500 hover:bg-slate-100"
        >
          <LogOut className="h-4 w-4" /> Sign out
        </button>
      </aside>

      <div className="flex-1 flex flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3">
          <div className="flex items-center gap-4 text-xs">
            <span className="rounded-md bg-slate-900 px-2.5 py-1 font-semibold uppercase text-white">{entitlements?.tier || "free"} Plan</span>
            <span className="font-mono text-slate-700">Tailor Credits: <strong>{entitlements?.tailoring_credits_remaining ?? 0}</strong></span>
            <span className="font-mono text-slate-700">Auto-Apply Credits: <strong>{entitlements?.auto_apply_credits_remaining ?? 0}</strong></span>
          </div>
          <button onClick={() => { setPaywallReason(""); setPaywallOpen(true); }} className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-800">
            <CreditCard className="h-4 w-4" /> Plans &amp; Credits
          </button>
        </header>

        <main className="flex-1 p-6 max-w-6xl w-full mx-auto">
          {dashErr && (
            <div className="mb-4 flex items-center justify-between rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
              <span>{dashErr}</span>
              <button type="button" onClick={refreshAll} className="rounded bg-amber-700 px-2.5 py-1 font-semibold text-white">Retry</button>
            </div>
          )}
          {tab === "onboarding" && (
            <OnboardingProfileView token={token} profileData={profileData} baseCvs={baseCvs} credentials={credentials} qaList={qaList} onRefresh={refreshAll} onPaywall={(m) => { setPaywallReason(m); setPaywallOpen(true); }} />
          )}
          {tab === "jobs" && (
            <JobFeedView token={token} jobs={jobs} onRefresh={refreshAll} onPaywall={(m) => { setPaywallReason(m); setPaywallOpen(true); }} onSwitchTab={setTab} />
          )}
          {tab === "tailoring" && (
            <TailoringStudioView token={token} docs={docs} onRefresh={refreshAll} onPaywall={(m) => { setPaywallReason(m); setPaywallOpen(true); }} onSwitchTab={setTab} />
          )}
          {tab === "queue" && <AutoApplyQueueView token={token} applications={applications} onRefresh={refreshAll} />}
          {tab === "tracker" && <ApplicationTrackerView token={token} applications={applications} />}
        </main>
      </div>

      <PaywallModal open={paywallOpen} reason={paywallReason} currentTier={entitlements?.tier || "free"} onClose={() => setPaywallOpen(false)} onSelectPlan={handleCheckout} />
    </div>
  );
}
