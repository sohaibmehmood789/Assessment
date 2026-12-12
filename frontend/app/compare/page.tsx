"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import ProductImage from "@/components/ProductImage";
import { Alert, Badge, Button, Card, Empty, Input, Select, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { rupees, timeAgo } from "@/lib/format";
import type { CartCompare, CompareProduct, CompareSearch, Platform } from "@/lib/types";

const SORTS = [
  ["relevance", "Relevance"],
  ["price_asc", "Price: low → high"],
  ["price_desc", "Price: high → low"],
  ["savings", "Biggest savings"],
  ["discount", "Highest discount"],
  ["eta", "Fastest delivery"],
] as const;

export default function ComparePage() {
  const { user } = useAuth();
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [q, setQ] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [inStock, setInStock] = useState(false);
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [sort, setSort] = useState("relevance");
  const [data, setData] = useState<CompareSearch | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [basket, setBasket] = useState<Record<number, { name: string; qty: number }>>({});
  const [basketResult, setBasketResult] = useState<CartCompare | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    api.get<Platform[]>("/api/platforms").then(setPlatforms).catch(() => {});
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get<CompareSearch>("/api/compare/search", {
        q: submitted,
        platforms: selected.join(","),
        in_stock_only: inStock || undefined,
        min_price: minPrice || undefined,
        max_price: maxPrice || undefined,
        sort,
      });
      setData(res);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setLoading(false);
    }
  }, [submitted, selected, inStock, minPrice, maxPrice, sort]);

  useEffect(() => {
    load();
  }, [load]);

  const basketIds = Object.keys(basket).map(Number);
  useEffect(() => {
    if (!basketIds.length) return setBasketResult(null);
    api
      .post<CartCompare>("/api/compare/cart", { items: basketIds.map((id) => ({ catalog_product_id: id, quantity: basket[id].qty })) })
      .then(setBasketResult)
      .catch((e) => setError(errorText(e)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(basket)]);

  const togglePlatform = (slug: string) => setSelected((s) => (s.includes(slug) ? s.filter((x) => x !== slug) : [...s, slug]));

  const refresh = async () => {
    setRefreshing(true);
    try {
      await api.post("/api/admin/scrape/refresh");
      setTimeout(() => {
        load();
        setRefreshing(false);
      }, 1500);
    } catch (e) {
      setError(errorText(e));
      setRefreshing(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
      {/* ---------------- filters */}
      <aside className="space-y-4">
        <Card className="space-y-4 p-4">
          <h2 className="font-semibold">Filters</h2>
          <div>
            <p className="mb-2 text-xs font-medium text-slate-600">Platforms</p>
            {platforms.map((p) => (
              <label key={p.slug} className="flex items-center gap-2 py-1 text-sm">
                <input type="checkbox" checked={selected.includes(p.slug)} onChange={() => togglePlatform(p.slug)} />
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: p.color }} />
                {p.name}
              </label>
            ))}
            <p className="mt-1 text-xs text-slate-400">None selected = all platforms</p>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={inStock} onChange={(e) => setInStock(e.target.checked)} />
            In stock only
          </label>
          <div className="grid grid-cols-2 gap-2">
            <Input label="Min ₹" type="number" min={0} value={minPrice} onChange={(e) => setMinPrice(e.target.value)} />
            <Input label="Max ₹" type="number" min={0} value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} />
          </div>
          <Select label="Sort by" value={sort} onChange={(e) => setSort(e.target.value)}>
            {SORTS.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </Select>
        </Card>

        <BasketPanel basket={basket} setBasket={setBasket} result={basketResult} />
      </aside>

      {/* ---------------- results */}
      <section className="space-y-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setSubmitted(q.trim());
          }}
          className="flex gap-2"
        >
          <Input placeholder="Search groceries — e.g. amul milk, atta, maggi" value={q} onChange={(e) => setQ(e.target.value)} />
          <Button type="submit">Search</Button>
        </form>

        <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-slate-500">
          <span>
            {data ? `${data.total} product${data.total === 1 ? "" : "s"}` : ""}
            {data && ` · pincode ${data.pincode}`}
            {submitted && ` · “${submitted}”`}
          </span>
          {user?.role === "admin" && (
            <Button size="sm" variant="secondary" onClick={refresh} disabled={refreshing}>
              {refreshing ? "Refreshing…" : "↻ Refresh prices now"}
            </Button>
          )}
        </div>

        {error && <Alert>{error}</Alert>}
        {loading ? (
          <Spinner label="Fetching prices…" />
        ) : !data?.items.length ? (
          <Empty title="No products found">Try a broader search like “milk” or clear the filters.</Empty>
        ) : (
          <div className="grid gap-4 2xl:grid-cols-2">
            {data.items.map((item) => (
              <CompareCard
                key={item.id}
                item={item}
                inBasket={!!basket[item.id]}
                onAdd={() => setBasket((b) => ({ ...b, [item.id]: { name: item.name, qty: (b[item.id]?.qty || 0) + 1 } }))}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function CompareCard({ item, onAdd, inBasket }: { item: CompareProduct; onAdd: () => void; inBasket: boolean }) {
  return (
    <Card className="flex flex-col p-4">
      <div className="flex gap-4">
        <div className="w-24 shrink-0">
          <ProductImage src={item.image_url} alt={item.name} hint={item.category || ""} />
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold leading-snug">
            <Link href={`/compare/${item.id}`} className="hover:text-emerald-700">
              {item.name}
            </Link>
          </h3>
          <p className="text-sm text-slate-500">
            {[item.brand, item.quantity_label, item.category].filter(Boolean).join(" · ")}
          </p>
          {item.lowest_price !== null && (
            <p className="mt-1 text-sm">
              Best: <b className="text-emerald-700">{rupees(item.lowest_price)}</b> on {item.lowest_platform}
              {!!item.savings && <span className="ml-2 text-xs text-slate-500">save up to {rupees(item.savings)}</span>}
            </p>
          )}
        </div>
      </div>

      <table className="mt-3 w-full text-sm [&_td]:whitespace-nowrap [&_td]:pr-3 [&_th]:pr-3">
        <thead>
          <tr className="text-left text-xs text-slate-500">
            <th className="py-1 font-medium">Platform</th>
            <th className="py-1 font-medium">Price</th>
            <th className="py-1 font-medium">Discount</th>
            <th className="py-1 font-medium">Stock</th>
            <th className="py-1 font-medium">ETA</th>
          </tr>
        </thead>
        <tbody>
          {item.prices.map((p) => (
            <tr key={p.platform.slug} className={`border-t border-slate-100 ${p.is_lowest ? "bg-emerald-50" : ""} ${!p.in_stock ? "text-slate-400" : ""}`}>
              <td className="py-1.5">
                <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: p.platform.color }} />
                <span title={p.external_title}>{p.platform.name}</span>
              </td>
              <td className="py-1.5">
                <b className={p.is_lowest ? "text-emerald-700" : ""}>{rupees(p.price)}</b>
                {p.mrp && p.mrp > p.price && <span className="ml-1 text-xs text-slate-400 line-through">{rupees(p.mrp)}</span>}
                {p.is_lowest && (
                  <span className="ml-2">
                    <Badge tone="delivered">Lowest</Badge>
                  </span>
                )}
              </td>
              <td className="py-1.5">{p.discount_pct ? `${p.discount_pct}% off` : "—"}</td>
              <td className="py-1.5">{p.in_stock ? "In stock" : <Badge tone="cancelled">Out of stock</Badge>}</td>
              <td className="py-1.5">{p.delivery_eta_minutes ? `${p.delivery_eta_minutes} min` : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
        <span title={item.last_updated || ""}>Updated {timeAgo(item.last_updated)}</span>
        <Button size="sm" variant={inBasket ? "secondary" : "primary"} onClick={onAdd}>
          {inBasket ? "+1 in basket" : "Add to basket"}
        </Button>
      </div>
    </Card>
  );
}

function BasketPanel({
  basket,
  setBasket,
  result,
}: {
  basket: Record<number, { name: string; qty: number }>;
  setBasket: React.Dispatch<React.SetStateAction<Record<number, { name: string; qty: number }>>>;
  result: CartCompare | null;
}) {
  const ids = Object.keys(basket).map(Number);
  const cheapest = useMemo(() => result?.platforms.find((p) => p.complete), [result]);
  return (
    <Card className="p-4">
      <h2 className="font-semibold">Basket comparison</h2>
      {!ids.length ? (
        <p className="mt-2 text-sm text-slate-500">Add products to see which app is cheapest for your whole basket.</p>
      ) : (
        <>
          <ul className="mt-2 space-y-1 text-sm">
            {ids.map((id) => (
              <li key={id} className="flex items-center justify-between gap-2">
                <span className="truncate">
                  {basket[id].qty}× {basket[id].name}
                </span>
                <button
                  className="text-xs text-rose-600"
                  onClick={() =>
                    setBasket((b) => {
                      const n = { ...b };
                      delete n[id];
                      return n;
                    })
                  }
                >
                  remove
                </button>
              </li>
            ))}
          </ul>
          {result && (
            <div className="mt-3 space-y-1.5 border-t border-slate-100 pt-3 text-sm">
              {result.platforms.map((p) => (
                <div key={p.platform.slug} className={`rounded-md px-2 py-1 ${p === cheapest ? "bg-emerald-50 font-semibold text-emerald-800" : ""}`}>
                  <div className="flex justify-between">
                    <span>{p.platform.name}</span>
                    <span>{p.available_items ? rupees(p.total) : "—"}</span>
                  </div>
                  {!p.complete && (
                    <div className="text-xs font-normal text-rose-600">
                      {p.available_items ? `${p.available_items}/${ids.length} items · missing: ${p.missing_items.join(", ")}` : "none of these items available"}
                    </div>
                  )}
                  {p.complete && p.max_eta_minutes && <div className="text-xs font-normal text-slate-500">delivery in ~{p.max_eta_minutes} min</div>}
                </div>
              ))}
              <p className="pt-1 text-xs text-slate-500">
                Cheapest if split across apps: <b>{rupees(result.best_split_total)}</b>
              </p>
            </div>
          )}
        </>
      )}
    </Card>
  );
}
