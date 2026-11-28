import type { FC } from "react";

interface OnyxLogoProps {
  size?: number;
  dark?: boolean;
  subtitle?: string;
}

/** Geometric faceted obsidian-and-emerald ONYX mark and wordmark. */
export const OnyxLogo: FC<OnyxLogoProps> = ({ size = 28, dark = false, subtitle }) => {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="onyx-gem-bg" x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#0F172A" />
            <stop offset="55%" stopColor="#090D16" />
            <stop offset="100%" stopColor="#1E293B" />
          </linearGradient>
          <linearGradient id="onyx-edge-accent" x1="12" y1="8" x2="52" y2="56" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#34D399" />
            <stop offset="50%" stopColor="#10B981" />
            <stop offset="100%" stopColor="#06B6D4" />
          </linearGradient>
        </defs>
        <polygon
          points="32,4 56,18 56,46 32,60 8,46 8,18"
          fill="url(#onyx-gem-bg)"
          stroke="url(#onyx-edge-accent)"
          strokeWidth="2.5"
        />
        <polygon points="32,12 48,21 32,31 16,21" fill="#1E293B" opacity="0.9" />
        <polygon points="16,21 32,31 32,52 16,42" fill="#0B1220" />
        <polygon points="48,21 48,42 32,52 32,31" fill="#0F172A" />
        <polyline
          points="16,21 32,31 48,21"
          stroke="url(#onyx-edge-accent)"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <line
          x1="32"
          y1="31"
          x2="32"
          y2="52"
          stroke="url(#onyx-edge-accent)"
          strokeWidth="2"
          strokeLinecap="round"
        />
      </svg>
      <div className="flex flex-col leading-none">
        <span
          className={`text-lg font-extrabold tracking-[0.16em] ${
            dark ? "text-white" : "text-slate-950"
          }`}
        >
          ONYX
        </span>
        {subtitle && (
          <span
            className={`mt-0.5 text-[10px] font-semibold uppercase tracking-[0.18em] ${
              dark ? "text-emerald-400" : "text-emerald-700"
            }`}
          >
            {subtitle}
          </span>
        )}
      </div>
    </div>
  );
};
