"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import ProductImage from "@/components/ProductImage";
import { Alert, Badge, Button, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useCart } from "@/lib/cart";
import { rupees } from "@/lib/format";
import type { Product } from "@/lib/types";

export default function ProductDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { add } = useCart();
  const [p, setP] = useState<Product | null>(null);
  const [qty, setQty] = useState(1);
  const [error, setError] = useState("");
  const [added, setAdded] = useState(false);

  useEffect(() => {
    api.get<Product>(`/api/products/${id}`).then(setP).catch((e) => setError(errorText(e)));
  }, [id]);

  if (error) return <Alert>{error}</Alert>;
  if (!p) return <Spinner />;

  return (
    <div className="space-y-4">
      <Link href="/shop" className="text-sm text-emerald-700">
        ← Back to marketplace
      </Link>
      <div className="grid gap-8 md:grid-cols-2">
        <ProductImage src={p.image_url} alt={p.name} hint={p.category?.name} size="lg" />
        <div className="space-y-3">
          {p.category && <Badge>{p.category.name}</Badge>}
          <h1 className="text-2xl font-bold">{p.name}</h1>
          <p className="text-slate-500">{p.unit}</p>
          <p className="text-3xl font-semibold">
            {rupees(p.price)}
            {p.mrp && p.mrp > p.price && <span className="ml-2 text-lg text-slate-400 line-through">{rupees(p.mrp)}</span>}
            {p.discount_pct && <span className="ml-2 text-base text-emerald-700">{p.discount_pct}% off</span>}
          </p>
          <p className="text-sm">
            Sold by <b>{p.vendor.store_name}</b>
          </p>
          <p className="text-sm text-slate-600">{p.description}</p>
          <p className="text-sm">
            {p.stock > 0 ? (
              <span className="text-emerald-700">{p.stock <= 5 ? `Only ${p.stock} left` : "In stock"}</span>
            ) : (
              <span className="text-rose-600">Out of stock</span>
            )}
          </p>
          {p.stock > 0 && (
            <div className="flex items-center gap-3">
              <div className="flex items-center rounded-lg border border-slate-300">
                <button className="px-3 py-2" onClick={() => setQty(Math.max(1, qty - 1))}>
                  −
                </button>
                <span className="w-8 text-center">{qty}</span>
                <button className="px-3 py-2" onClick={() => setQty(Math.min(p.stock, qty + 1))}>
                  +
                </button>
              </div>
              <Button
                onClick={() => {
                  add(p, qty);
                  setAdded(true);
                }}
              >
                Add to cart
              </Button>
              {added && (
                <Link href="/cart" className="text-sm text-emerald-700">
                  ✓ Added — view cart
                </Link>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
