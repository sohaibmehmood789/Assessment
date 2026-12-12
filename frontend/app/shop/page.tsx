"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import ProductImage from "@/components/ProductImage";
import { Alert, Badge, Button, Card, Empty, Input, Select, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useCart } from "@/lib/cart";
import { rupees } from "@/lib/format";
import type { Category, ProductPage, VendorBrief } from "@/lib/types";

const PAGE_SIZE = 12;

export default function ShopPage() {
  const { add } = useCart();
  const [categories, setCategories] = useState<Category[]>([]);
  const [vendors, setVendors] = useState<VendorBrief[]>([]);
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [vendor, setVendor] = useState("");
  const [sort, setSort] = useState("newest");
  const [inStock, setInStock] = useState(false);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<ProductPage | null>(null);
  const [error, setError] = useState("");
  const [added, setAdded] = useState<number | null>(null);

  useEffect(() => {
    api.get<Category[]>("/api/categories").then(setCategories).catch(() => {});
    api.get<VendorBrief[]>("/api/vendors").then(setVendors).catch(() => {});
  }, []);

  useEffect(() => {
    setData(null);
    api
      .get<ProductPage>("/api/products", { q: search, category, vendor, sort, in_stock: inStock || undefined, page, page_size: PAGE_SIZE })
      .then(setData)
      .catch((e) => setError(errorText(e)));
  }, [search, category, vendor, sort, inStock, page]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Marketplace</h1>
          <p className="text-sm text-slate-500">Products from {vendors.length} verified local vendors</p>
        </div>
        <form
          className="flex w-full max-w-md gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setPage(1);
            setSearch(q.trim());
          }}
        >
          <Input placeholder="Search products…" value={q} onChange={(e) => setQ(e.target.value)} />
          <Button>Search</Button>
        </form>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => {
            setCategory("");
            setPage(1);
          }}
          className={`rounded-full px-3 py-1 text-sm ${!category ? "bg-emerald-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200"}`}
        >
          All
        </button>
        {categories.map((c) => (
          <button
            key={c.id}
            onClick={() => {
              setCategory(c.slug);
              setPage(1);
            }}
            className={`rounded-full px-3 py-1 text-sm ${category === c.slug ? "bg-emerald-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200"}`}
          >
            {c.name}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="w-48">
          <Select value={vendor} onChange={(e) => { setVendor(e.target.value); setPage(1); }}>
            <option value="">All vendors</option>
            {vendors.map((v) => (
              <option key={v.id} value={v.slug}>
                {v.store_name}
              </option>
            ))}
          </Select>
        </div>
        <div className="w-48">
          <Select value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="newest">Newest</option>
            <option value="price_asc">Price: low → high</option>
            <option value="price_desc">Price: high → low</option>
            <option value="name">Name A–Z</option>
          </Select>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={inStock} onChange={(e) => { setInStock(e.target.checked); setPage(1); }} /> In stock only
        </label>
        {data && <span className="ml-auto text-sm text-slate-500">{data.total} products</span>}
      </div>

      {error && <Alert>{error}</Alert>}
      {!data ? (
        <Spinner />
      ) : !data.items.length ? (
        <Empty title="No products match your filters" />
      ) : (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4">
          {data.items.map((p) => (
            <Card key={p.id} className="flex flex-col p-3">
              <Link href={`/shop/${p.id}`}>
                <ProductImage src={p.image_url} alt={p.name} hint={p.category?.name} />
              </Link>
              <div className="mt-2 flex-1">
                <Link href={`/shop/${p.id}`} className="line-clamp-2 text-sm font-medium hover:text-emerald-700">
                  {p.name}
                </Link>
                <p className="text-xs text-slate-500">
                  {p.unit} · {p.vendor.store_name}
                </p>
                <p className="mt-1">
                  <b>{rupees(p.price)}</b>
                  {p.mrp && p.mrp > p.price && <span className="ml-1 text-xs text-slate-400 line-through">{rupees(p.mrp)}</span>}
                  {p.discount_pct && <span className="ml-1 text-xs font-medium text-emerald-700">{p.discount_pct}% off</span>}
                </p>
              </div>
              {p.stock > 0 ? (
                <Button
                  size="sm"
                  className="mt-2"
                  onClick={() => {
                    add(p);
                    setAdded(p.id);
                    setTimeout(() => setAdded(null), 1200);
                  }}
                >
                  {added === p.id ? "✓ Added" : "Add to cart"}
                </Button>
              ) : (
                <div className="mt-2 text-center">
                  <Badge tone="cancelled">Out of stock</Badge>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}

      {pages > 1 && (
        <div className="flex items-center justify-center gap-2">
          <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            ← Prev
          </Button>
          <span className="text-sm text-slate-500">
            Page {page} of {pages}
          </span>
          <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>
            Next →
          </Button>
        </div>
      )}
    </div>
  );
}
