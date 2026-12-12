"use client";

import { useState } from "react";

const EMOJI: [RegExp, string][] = [
  [/milk|dairy|paneer|curd/i, "🥛"],
  [/butter|cheese/i, "🧈"],
  [/egg/i, "🥚"],
  [/atta|flour|wheat/i, "🌾"],
  [/salt/i, "🧂"],
  [/oil/i, "🫗"],
  [/noodle|maggi/i, "🍜"],
  [/chip|lay/i, "🥔"],
  [/bread|bakery/i, "🍞"],
  [/tea|coffee/i, "☕"],
  [/cola|drink|beverage|juice/i, "🥤"],
  [/banana/i, "🍌"],
  [/onion|vegetable/i, "🧅"],
  [/fruit/i, "🍎"],
  [/soap|bar|dove|care/i, "🧼"],
];

function emojiFor(text: string) {
  return EMOJI.find(([re]) => re.test(text))?.[1] ?? "🛒";
}

/** Shows the product image, or a category emoji tile if there is none / it fails to load. */
export default function ProductImage({ src, alt, hint = "", size = "md" }: { src?: string | null; alt: string; hint?: string; size?: "sm" | "md" | "lg" }) {
  const [failed, setFailed] = useState(false);
  const box = { sm: "h-14 w-14 text-2xl", md: "h-28 w-full text-5xl", lg: "h-72 w-full text-8xl" }[size];
  if (src && !failed) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt={alt} onError={() => setFailed(true)} className={`${box} rounded-lg bg-slate-50 object-contain`} />;
  }
  return (
    <div className={`${box} flex items-center justify-center rounded-lg bg-gradient-to-br from-emerald-50 to-amber-50`} aria-label={alt}>
      {emojiFor(`${alt} ${hint}`)}
    </div>
  );
}
