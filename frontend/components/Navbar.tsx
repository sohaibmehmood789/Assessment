"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { useCart } from "@/lib/cart";

export default function Navbar() {
  const { user, logout } = useAuth();
  const { count } = useCart();
  const path = usePathname();
  const router = useRouter();

  const link = (href: string, label: string) => (
    <Link
      href={href}
      className={`rounded-md px-3 py-1.5 text-sm font-medium ${
        path === href || (href !== "/" && path.startsWith(href)) ? "bg-emerald-50 text-emerald-700" : "text-slate-600 hover:text-slate-900"
      }`}
    >
      {label}
    </Link>
  );

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/90 backdrop-blur">
      <nav className="mx-auto flex max-w-7xl items-center gap-2 px-4 py-3">
        <Link href="/" className="mr-4 flex items-center gap-2 font-bold text-slate-900">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-600 text-white">Q</span>
          QuickCompare
        </Link>
        {link("/compare", "Compare prices")}
        {link("/shop", "Marketplace")}
        {user?.role === "customer" && link("/orders", "My orders")}
        {user?.role === "vendor" && link("/vendor", "Vendor dashboard")}
        {user?.role === "admin" && link("/admin", "Admin")}

        <div className="ml-auto flex items-center gap-2">
          <Link href="/cart" className="relative rounded-md px-3 py-1.5 text-sm font-medium text-slate-600 hover:text-slate-900">
            🛒 Cart
            {count > 0 && (
              <span className="absolute -right-1 -top-1 rounded-full bg-emerald-600 px-1.5 text-[10px] font-bold text-white">{count}</span>
            )}
          </Link>
          {user ? (
            <>
              <span className="hidden text-sm text-slate-500 sm:inline">
                {user.full_name} · <span className="capitalize">{user.role}</span>
              </span>
              <button
                onClick={() => {
                  logout();
                  router.push("/");
                }}
                className="rounded-md px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100"
              >
                Log out
              </button>
            </>
          ) : (
            <>
              {link("/login", "Log in")}
              <Link href="/register" className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700">
                Sign up
              </Link>
            </>
          )}
        </div>
      </nav>
    </header>
  );
}
