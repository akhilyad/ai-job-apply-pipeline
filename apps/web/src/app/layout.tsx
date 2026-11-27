import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ApplyPilot — Multi-Tenant ATS Automation",
  description: "Automated job discovery, CV tailoring, and Workday/LinkedIn application pipelines.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="antialiased min-h-screen bg-[#F8FAFC] text-[#0F172A]">{children}</body>
    </html>
  );
}
