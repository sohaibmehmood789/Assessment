"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import ProductImage from "@/components/ProductImage";
import { Alert, Badge, Card, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { dateTime, rupees, timeAgo } from "@/lib/format";
import type { CompareProduct } from "@/lib/types";

type Detail = CompareProduct & { history: { platform: string; price: number; in_stock: boolean; scraped_at: string }[] };

export default function CompareDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [data, setData] = useState<Detail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<Detail>(`/api/compare/products/${id}`).then(setData).catch((e) => setError(errorText(e)));
  }, [id]);

  if (error) return <Alert>{error}</Alert>;
  if (!data) return <Spinner />;

  return (
    <div className="space-y-6">
      <Link href="/compare" className="text-sm text-emerald-700">
        ← Back to comparison
      </Link>
      <div className="grid gap-6 md:grid-cols-[280px_1fr]">
        <ProductImage src={data.image_url} alt={data.name} hint={data.category || ""} size="lg" />
        <div>
          <h1 className="text-2xl font-bold">{data.name}</h1>
          <p className="text-slate-500">{[data.brand, data.quantity_label, data.category].filter(Boolean).join(" · ")}</p>
          <p className="mt-3 text-lg">
            Lowest: <b className="text-emerald-700">{rupees(data.lowest_price)}</b> on {data.lowest_platform}
          </p>
          <p className="text-xs text-slate-500">Last updated {timeAgo(data.last_updated)}</p>

          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {data.prices.map((p) => (
              <Card key={p.platform.slug} className={`p-4 ${p.is_lowest ? "ring-2 ring-emerald-500" : ""}`}>
                <div className="flex items-center justify-between">
                  <span className="font-medium">
                    <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: p.platform.color }} />
                    {p.platform.name}
                  </span>
                  {p.is_lowest && <Badge tone="delivered">Lowest</Badge>}
                </div>
                <p className="mt-2 text-xl font-semibold">
                  {rupees(p.price)}
                  {p.mrp && p.mrp > p.price && <span className="ml-2 text-sm text-slate-400 line-through">{rupees(p.mrp)}</span>}
                </p>
                <p className="text-xs text-slate-500">
                  {p.in_stock ? "In stock" : "Out of stock"} · {p.discount_pct ? `${p.discount_pct}% off` : "no discount"}
                  {p.delivery_eta_minutes ? ` · ${p.delivery_eta_minutes} min` : ""}
                </p>
                <p className="mt-1 truncate text-xs text-slate-400" title={p.external_title}>
                  Listed as “{p.external_title}”
                </p>
                <p className="text-xs text-slate-400">checked {dateTime(p.scraped_at)}</p>
              </Card>
            ))}
          </div>
        </div>
      </div>

      <Card className="p-4">
        <h2 className="font-semibold">Price history</h2>
        <p className="text-xs text-slate-500">A point is recorded each time a platform’s price or stock changes.</p>
        <table className="mt-3 w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500">
              <th className="py-1">When</th>
              <th className="py-1">Platform</th>
              <th className="py-1">Price</th>
              <th className="py-1">Stock</th>
            </tr>
          </thead>
          <tbody>
            {[...data.history].reverse().map((h, i) => (
              <tr key={i} className="border-t border-slate-100">
                <td className="py-1.5">{dateTime(h.scraped_at)}</td>
                <td>{h.platform}</td>
                <td>{rupees(h.price)}</td>
                <td>{h.in_stock ? "In stock" : "Out of stock"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
