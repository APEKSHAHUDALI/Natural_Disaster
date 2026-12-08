import type { HazardType, SeverityTier } from "../types/api";

export const HAZARD_META: Record<
  HazardType,
  { label: string; short: string; color: string; bg: string }
> = {
  EARTHQUAKE: { label: "Earthquake", short: "EQ", color: "#FF4D37", bg: "rgba(255, 77, 55, 0.14)" },
  FLOOD: { label: "Flood", short: "FL", color: "#276EF1", bg: "rgba(39, 110, 241, 0.14)" },
  TORNADO: { label: "Tornado", short: "TR", color: "#B85DF5", bg: "rgba(184, 93, 245, 0.14)" },
  SEVERE_STORM: { label: "Severe Storm", short: "SS", color: "#FFC043", bg: "rgba(255, 192, 67, 0.14)" },
  HAIL: { label: "Hail", short: "HL", color: "#00C2B8", bg: "rgba(0, 194, 184, 0.14)" },
  LANDSLIDE: { label: "Landslide", short: "LS", color: "#FF7D3B", bg: "rgba(255, 125, 59, 0.14)" },
  WILDFIRE: { label: "Wildfire", short: "WF", color: "#FF2E63", bg: "rgba(255, 46, 99, 0.14)" },
};

export const SEVERITY_META: Record<
  SeverityTier,
  { label: string; color: string; bg: string; border: string }
> = {
  MINOR: {
    label: "Minor",
    color: "#8E8E93",
    bg: "rgba(142, 142, 147, 0.14)",
    border: "rgba(142, 142, 147, 0.3)",
  },
  MODERATE: {
    label: "Moderate",
    color: "#276EF1",
    bg: "rgba(39, 110, 241, 0.14)",
    border: "rgba(39, 110, 241, 0.35)",
  },
  SEVERE: {
    label: "Severe",
    color: "#FFC043",
    bg: "rgba(255, 192, 67, 0.14)",
    border: "rgba(255, 192, 67, 0.35)",
  },
  CATASTROPHIC: {
    label: "Catastrophic",
    color: "#FF4D37",
    bg: "rgba(255, 77, 55, 0.16)",
    border: "rgba(255, 77, 55, 0.45)",
  },
};

export const MONTH_LABELS = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

export function formatNumber(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return new Intl.NumberFormat("en-US").format(Math.round(n));
}

export function formatCompact(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(n);
}

export function formatUsd(n: number | null | undefined, compact = true): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  if (n === 0) return "$0";
  if (compact) {
    if (n >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
    if (n >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
    if (n >= 1e3) return `$${(n / 1e3).toFixed(0)}K`;
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(n);
}

export function formatDateShort(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 10);
  return d.toISOString().slice(0, 10);
}

export function formatDateTimeUtc(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toISOString().replace("T", " ").slice(0, 16) + " UTC";
}

export function hazardLabel(h: string): string {
  return HAZARD_META[h as HazardType]?.label ?? h.replace(/_/g, " ");
}
