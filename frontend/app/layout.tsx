import type { Metadata } from "next";
import Navbar from "@/components/Navbar";
import Providers from "./providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "QuickCompare — grocery price comparison & marketplace",
  description: "Compare Blinkit, Zepto, Instamart and BigBasket prices, and shop from local vendors.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Providers>
          <Navbar />
          <main className="mx-auto max-w-7xl px-4 py-8">{children}</main>
          <footer className="border-t border-slate-200 py-6 text-center text-xs text-slate-500">
            Prices are collected periodically and may differ from the live app. Always check the platform before ordering.
          </footer>
        </Providers>
      </body>
    </html>
  );
}
