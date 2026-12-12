"use client";

import Link from "next/link";
import ProductImage from "@/components/ProductImage";
import { Button, Card, Empty } from "@/components/ui";
import { useCart, type CartLine } from "@/lib/cart";
import { rupees } from "@/lib/format";

export default function CartPage() {
  const { lines, total, setQty, remove } = useCart();

  if (!lines.length)
    return (
      <Empty title="Your cart is empty">
        <Link href="/shop" className="text-emerald-700">
          Browse the marketplace →
        </Link>
      </Empty>
    );

  // Preview of vendor-wise order splitting: one shipment per vendor.
  const byVendor = lines.reduce<Record<string, CartLine[]>>((acc, l) => {
    (acc[l.product.vendor.store_name] ||= []).push(l);
    return acc;
  }, {});

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">Cart</h1>
        {Object.entries(byVendor).map(([vendor, ls]) => (
          <Card key={vendor} className="p-4">
            <p className="mb-2 text-sm font-semibold text-slate-600">📦 Shipment from {vendor}</p>
            {ls.map((l) => (
              <div key={l.product.id} className="flex items-center gap-3 border-t border-slate-100 py-3">
                <ProductImage src={l.product.image_url} alt={l.product.name} hint={l.product.category?.name} size="sm" />
                <div className="flex-1">
                  <p className="text-sm font-medium">{l.product.name}</p>
                  <p className="text-xs text-slate-500">
                    {l.product.unit} · {rupees(l.product.price)} each
                  </p>
                </div>
                <div className="flex items-center rounded-lg border border-slate-300 text-sm">
                  <button className="px-2 py-1" onClick={() => setQty(l.product.id, l.quantity - 1)}>
                    −
                  </button>
                  <span className="w-6 text-center">{l.quantity}</span>
                  <button className="px-2 py-1" onClick={() => setQty(l.product.id, l.quantity + 1)}>
                    +
                  </button>
                </div>
                <span className="w-20 text-right text-sm font-medium">{rupees(l.quantity * l.product.price)}</span>
                <button className="text-xs text-rose-600" onClick={() => remove(l.product.id)}>
                  Remove
                </button>
              </div>
            ))}
          </Card>
        ))}
      </div>
      <Card className="h-fit space-y-3 p-4">
        <h2 className="font-semibold">Summary</h2>
        <div className="flex justify-between text-sm">
          <span>Subtotal</span>
          <span>{rupees(total)}</span>
        </div>
        <div className="flex justify-between text-sm">
          <span>Delivery</span>
          <span className="text-emerald-700">Free</span>
        </div>
        <div className="flex justify-between border-t border-slate-100 pt-2 font-semibold">
          <span>Total</span>
          <span>{rupees(total)}</span>
        </div>
        <p className="text-xs text-slate-500">
          Your order will be split into {Object.keys(byVendor).length} vendor shipment(s). Prices and stock are re-checked at checkout.
        </p>
        <Link href="/checkout">
          <Button className="w-full">Proceed to checkout</Button>
        </Link>
      </Card>
    </div>
  );
}
