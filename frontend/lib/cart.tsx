"use client";

import { createContext, useContext, useEffect, useState } from "react";
import type { Product } from "./types";

// Marketplace cart lives in localStorage; the server re-validates price & stock at checkout.
export interface CartLine {
  product: Product;
  quantity: number;
}

interface CartCtx {
  lines: CartLine[];
  count: number;
  total: number;
  add: (p: Product, qty?: number) => void;
  setQty: (productId: number, qty: number) => void;
  remove: (productId: number) => void;
  clear: () => void;
}

const Ctx = createContext<CartCtx | null>(null);
const KEY = "qc_cart";

export function CartProvider({ children }: { children: React.ReactNode }) {
  const [lines, setLines] = useState<CartLine[]>([]);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    try {
      setLines(JSON.parse(localStorage.getItem(KEY) || "[]"));
    } catch {
      /* ignore corrupt storage */
    }
    setReady(true);
  }, []);

  useEffect(() => {
    if (ready) localStorage.setItem(KEY, JSON.stringify(lines));
  }, [lines, ready]);

  const add = (p: Product, qty = 1) =>
    setLines((ls) => {
      const found = ls.find((l) => l.product.id === p.id);
      if (found) return ls.map((l) => (l.product.id === p.id ? { ...l, quantity: Math.min(l.quantity + qty, p.stock) } : l));
      return [...ls, { product: p, quantity: Math.min(qty, p.stock) }];
    });

  const setQty = (id: number, qty: number) =>
    setLines((ls) => ls.map((l) => (l.product.id === id ? { ...l, quantity: Math.max(1, Math.min(qty, l.product.stock)) } : l)));

  const remove = (id: number) => setLines((ls) => ls.filter((l) => l.product.id !== id));
  const clear = () => setLines([]);

  const count = lines.reduce((n, l) => n + l.quantity, 0);
  const total = lines.reduce((n, l) => n + l.quantity * l.product.price, 0);

  return <Ctx.Provider value={{ lines, count, total, add, setQty, remove, clear }}>{children}</Ctx.Provider>;
}

export function useCart() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useCart outside CartProvider");
  return c;
}
