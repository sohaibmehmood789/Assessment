const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });

export const rupees = (n: number | null | undefined) => (n === null || n === undefined ? "—" : inr.format(n));

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "never";
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

export const dateTime = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });

export const statusColor: Record<string, string> = {
  pending: "bg-amber-100 text-amber-800",
  confirmed: "bg-sky-100 text-sky-800",
  packed: "bg-indigo-100 text-indigo-800",
  shipped: "bg-violet-100 text-violet-800",
  delivered: "bg-emerald-100 text-emerald-800",
  cancelled: "bg-rose-100 text-rose-800",
  processing: "bg-blue-100 text-blue-800",
  approved: "bg-emerald-100 text-emerald-800",
  rejected: "bg-rose-100 text-rose-800",
  suspended: "bg-slate-200 text-slate-700",
  captured: "bg-emerald-100 text-emerald-800",
  refunded: "bg-rose-100 text-rose-800",
  partially_refunded: "bg-orange-100 text-orange-800",
  accrued: "bg-amber-100 text-amber-800",
  settled: "bg-emerald-100 text-emerald-800",
  reversed: "bg-rose-100 text-rose-800",
  paid: "bg-emerald-100 text-emerald-800",
  success: "bg-emerald-100 text-emerald-800",
  partial: "bg-orange-100 text-orange-800",
  blocked: "bg-rose-100 text-rose-800",
  failed: "bg-rose-100 text-rose-800",
  running: "bg-sky-100 text-sky-800",
};
