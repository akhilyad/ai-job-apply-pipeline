import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ONYX — Multi-Tenant ATS Automation",
  description: "Automated job discovery, CV tailoring, and Workday and direct career portal pipelines.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="antialiased min-h-screen bg-[#F8FAFC] text-[#0F172A]">{children}</body>
    </html>
  );
}
