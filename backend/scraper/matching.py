"""Cross-platform product matching.

"Amul Taaza Toned Milk (500 ml)" on Blinkit and "Amul Taaza Toned Fresh Milk
500ml Pouch" on Zepto are the same SKU; "Amul Gold Full Cream Milk 500 ml" is
not. Strategy:

1. Normalise the title: lowercase, strip punctuation, unify spellings, drop
   packaging/marketing noise words.
2. Extract structured attributes: brand (dictionary lookup, longest match) and
   pack size (regex, converted to a base unit: g / ml / pc; "2 x 500 ml" ->
   1000 ml).
3. Blocking: only compare listings with the same brand AND same pack size
   (+/- 2%). This removes ~99% of candidate pairs and almost all false matches.
4. Inside a block, fuzzy-compare the remaining descriptive words with
   rapidfuzz's token_set_ratio (order-insensitive). Accept if >= threshold.
5. No match -> create a new canonical CatalogProduct.

Hard cases (variants with almost identical words) can be overridden with a
manual mapping table; with real data we'd also use barcodes (EAN) when a
platform exposes them, or an embedding model for semantic similarity.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

KNOWN_BRANDS = sorted(
    [
        "amul", "aashirvaad", "tata", "tata sampann", "fortune", "maggi", "nestle", "britannia", "parle",
        "mother dairy", "nandini", "coca cola", "pepsi", "lays", "haldirams", "surf excel", "dettol",
        "colgate", "saffola", "daawat", "india gate", "kissan", "kelloggs", "dabur", "patanjali", "bru",
        "nescafe", "red label", "taj mahal", "sunfeast", "mtr", "everest", "catch", "vim", "harpic",
        "head and shoulders", "dove", "lifebuoy", "real", "paper boat", "bisleri", "kinley", "epigamia",
    ],
    key=len,
    reverse=True,
)

SYNONYMS = {
    "iodised": "iodized",
    "ltr": "l", "litre": "l", "liter": "l", "litres": "l",
    "gm": "g", "gms": "g", "gram": "g", "grams": "g", "kgs": "kg",
    "pcs": "pc", "piece": "pc", "pieces": "pc", "unit": "pc", "units": "pc",
    "coca-cola": "coca cola", "haldiram's": "haldirams", "kellogg's": "kelloggs",
    "2-minute": "2 minute", "2min": "2 minute",
}

NOISE = {
    "fresh", "pouch", "pack", "packet", "of", "the", "with", "new", "bottle", "jar", "tetra", "box",
    "refill", "vacuum", "evaporated", "combo", "value", "saver", "buy", "online", "and", "a", "in",
    "x", "approx", "instant", "pet",
}

QTY_RE = re.compile(
    r"(?:(\d+)\s*[x×*]\s*)?(\d+(?:\.\d+)?)\s*(kg|g|mg|l|ml|pc)\b",
    re.IGNORECASE,
)
TO_BASE = {"kg": ("g", 1000), "g": ("g", 1), "mg": ("g", 0.001), "l": ("ml", 1000), "ml": ("ml", 1), "pc": ("pc", 1)}


@dataclass(frozen=True)
class ParsedTitle:
    raw: str
    normalized: str
    brand: str | None
    qty_value: float | None  # in base unit
    qty_unit: str | None  # g | ml | pc
    core: str  # descriptive words without brand / quantity / noise

    @property
    def qty_label(self) -> str | None:
        if self.qty_value is None:
            return None
        v, u = self.qty_value, self.qty_unit
        if u == "g" and v >= 1000:
            return f"{v / 1000:g} kg"
        if u == "ml" and v >= 1000:
            return f"{v / 1000:g} L"
        return f"{v:g} {u}"

    @property
    def match_key(self) -> str:
        return f"{self.brand or '-'}|{self.qty_value or '-'}{self.qty_unit or ''}|{' '.join(sorted(set(self.core.split())))}"


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    for k, v in SYNONYMS.items():
        if "-" in k or "'" in k:
            text = text.replace(k, v)
    text = re.sub(r"(\d)([a-z])", r"\1 \2", text)  # "500ml" -> "500 ml"
    text = re.sub(r"[^a-z0-9.x× ]+", " ", text)
    words = [SYNONYMS.get(w, w) for w in text.split()]
    return " ".join(words)


def parse_title(title: str) -> ParsedTitle:
    norm = normalize(title)

    qty_value = qty_unit = None
    matches = list(QTY_RE.finditer(norm))
    m = matches[-1] if matches else None  # last quantity mention wins ("Pack of 2 ... 500 ml")
    if m:
        mult = int(m.group(1)) if m.group(1) else 1
        unit, factor = TO_BASE[m.group(3).lower()]
        qty_value, qty_unit = round(float(m.group(2)) * factor * mult, 3), unit
        norm_wo_qty = (norm[: m.start()] + " " + norm[m.end():]).strip()
    else:
        norm_wo_qty = norm

    brand = next((b for b in KNOWN_BRANDS if re.search(rf"\b{re.escape(b)}\b", norm_wo_qty)), None)
    rest = re.sub(rf"\b{re.escape(brand)}\b", " ", norm_wo_qty) if brand else norm_wo_qty
    if brand is None and rest.split():
        brand = rest.split()[0]  # fallback: first word is usually the brand
        rest = " ".join(rest.split()[1:])
    core = " ".join(w for w in rest.split() if w not in NOISE and not re.fullmatch(r"[\d.x×]+", w))
    return ParsedTitle(raw=title, normalized=norm, brand=brand, qty_value=qty_value, qty_unit=qty_unit, core=core)


def same_quantity(a: ParsedTitle, b: ParsedTitle, tolerance: float = 0.02) -> bool:
    if a.qty_value is None or b.qty_value is None:
        return a.qty_value is None and b.qty_value is None
    if a.qty_unit != b.qty_unit:
        return False
    return abs(a.qty_value - b.qty_value) <= tolerance * max(a.qty_value, b.qty_value)


def similarity(a: ParsedTitle, b: ParsedTitle) -> float:
    """0-100. Returns 0 when the blocking keys (brand, pack size) differ."""
    if (a.brand or "") != (b.brand or "") or not same_quantity(a, b):
        return 0.0
    if not a.core and not b.core:
        return 100.0
    return float(fuzz.token_set_ratio(a.core, b.core))


def display_name(p: ParsedTitle) -> str:
    """A clean product name for the catalogue: title without the bracketed pack size."""
    name = re.sub(r"\s*[\(\[][^)\]]*[\)\]]", " ", p.raw)
    name = re.sub(
        r"(?:\d+\s*[x×]\s*)?\d+(?:\.\d+)?\s*(?:kgs?|g|gms?|grams?|ml|l|ltr|litres?|liters?|pcs?|pieces?)\b",
        " ",
        name,
        flags=re.IGNORECASE,
    )
    name = re.sub(r"\b(?:pouch|pack|packet|bottle|jar)\b", " ", name, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", name).strip(" -,")


class Matcher:
    """In-memory index of canonical products, blocked by (brand, unit)."""

    def __init__(self, threshold: int = 82):
        self.threshold = threshold
        self._blocks: dict[tuple[str, str | None], list[tuple[int, ParsedTitle]]] = {}
        self._keys: dict[str, int] = {}

    def add(self, catalog_id: int, parsed: ParsedTitle) -> None:
        self._blocks.setdefault((parsed.brand or "", parsed.qty_unit), []).append((catalog_id, parsed))
        self._keys[parsed.match_key] = catalog_id

    def match(self, parsed: ParsedTitle) -> tuple[int | None, float]:
        if parsed.match_key in self._keys:
            return self._keys[parsed.match_key], 100.0
        best_id, best = None, 0.0
        for cid, cand in self._blocks.get((parsed.brand or "", parsed.qty_unit), []):
            s = similarity(parsed, cand)
            if s > best:
                best_id, best = cid, s
        return (best_id, best) if best >= self.threshold else (None, best)
