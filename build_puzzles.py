"""
Natalie Portmandeau — Puzzle Pipeline
======================================
Reads a TMDB CSV, filters to top-N English films by vote_count,
finds all valid portmanteau title pairs, and writes puzzles.json.

Usage:
    python build_puzzles.py --csv movies.csv --out puzzles.json

Requirements:
    pip install pandas tqdm
"""

import argparse
import json
import re
import unicodedata
from itertools import combinations
from pathlib import Path

import pandas as pd
from tqdm import tqdm

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
TIERS = [100, 500, 1000, 10_000]       # rank tiers to tag each combo with
TOP_N = 10_000                          # how many films to load at all
MIN_PREFIX_LEN = 3                      # shortest partial overlap allowed (e.g. "Man" in Manhattan)
MIN_VOTES = 100                         # safety floor — ignore almost-unknown films
TMDB_IMG = "https://image.tmdb.org/t/p/w200"

# Words too generic to produce interesting portmanteaux
STOP_WORDS = {
    "the", "a", "an", "of", "in", "on", "at", "to", "and", "or",
    "is", "it", "if", "as", "by", "be", "my", "no", "so", "up",
    "i", "me", "we", "he", "she", "us",
}

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────
def normalise(text: str) -> str:
    """Lowercase, strip accents, remove non-alphanumeric (keep spaces)."""
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = text.lower()
    text = re.sub(r"[^a-z0-9 ]", "", text)
    return text.strip()


def tokenise(title: str) -> list[str]:
    """Split a normalised title into word tokens."""
    return normalise(title).split()


def year_from_date(date_str) -> int | None:
    """Extract year from a YYYY-MM-DD string."""
    try:
        return int(str(date_str)[:4])
    except (ValueError, TypeError):
        return None


def poster_url(path) -> str | None:
    if pd.isna(path) or not str(path).strip():
        return None
    p = str(path).strip()
    if not p.startswith("/"):
        p = "/" + p
    return TMDB_IMG + p


# ─────────────────────────────────────────────
# FRANCHISE / QUALITY FILTERS
# ─────────────────────────────────────────────
def is_franchise_pair(title_a: str, title_b: str, overlap: str) -> bool:
    """
    Return True if the pair looks like a same-franchise sequel match — i.e. boring.

    Catches cases like:
      "The Avengers"  +  "Avengers: Infinity War"   (title_a is basically just the overlap)
      "Spider-Man"    +  "Spider-Man: Homecoming"    (same)
      "Thor"          +  "Thor: Ragnarok"            (same)

    Rules:
      1. After removing the overlap token and stop words from title_a,
         if no meaningful words remain → franchise duplicate → reject.
         ("The Avengers" → remove "avengers", "the" → nothing left)

      2. If title_a and title_b share any significant word that is NOT
         the overlap token → likely franchise bleed → reject.
         ("Captain America: Civil War" + "Captain America: The Winter Soldier"
          would share "captain", "america")
    """
    tok_a = set(tokenise(title_a))
    tok_b = set(tokenise(title_b))
    ov    = normalise(overlap)

    # Rule 1: title_a is essentially just the overlap word
    meaningful_a = tok_a - STOP_WORDS - {ov}
    if len(meaningful_a) == 0:
        return True

    # Rule 2: shared meaningful words outside the overlap
    meaningful_b = tok_b - STOP_WORDS - {ov}
    shared = meaningful_a & meaningful_b
    if shared:
        return True

    return False


# ─────────────────────────────────────────────
# OVERLAP DETECTION
# ─────────────────────────────────────────────
def find_overlap(title_a: str, title_b: str) -> dict | None:
    """
    Try to form a portmanteau from title_a + title_b.

    Rules:
      Case 1 — Exact last word of A == first word of B
               result = A + " " + (B minus its first word)
               e.g. "The Grand Budapest Hotel" + "Hotel Rwanda"
                    → "The Grand Budapest Hotel Rwanda"

      Case 2 — Last word of A is a proper prefix of first word of B
               result = (A minus last word) + B
               e.g. "Rain Man" + "Manhattan"  →  "Rain Manhattan"
               e.g. "The Truman Show" + "Showgirls"  →  "The Truman Showgirls"

    Returns a dict with overlap info, or None if no match found.
    """
    tokens_a = tokenise(title_a)
    tokens_b = tokenise(title_b)

    if not tokens_a or not tokens_b:
        return None

    last_a = tokens_a[-1]
    first_b = tokens_b[0]

    # Skip stop words — not interesting enough
    if last_a in STOP_WORDS:
        return None

    # ── Case 1: exact word match ──
    if last_a == first_b:
        # Need at least one word left in B after removing the overlap
        if len(tokens_b) < 2:
            return None
        # Reconstruct display portmanteau
        # Find original-case versions of the split point in real titles
        words_b_original = title_b.split()
        portmanteau = title_a + " " + " ".join(words_b_original[1:])
        return {
            "type": "exact",
            "overlap": last_a,
            "portmanteau": portmanteau,
        }

    # ── Case 2: last word of A is a prefix of first word of B ──
    if (
        first_b.startswith(last_a)
        and len(last_a) >= MIN_PREFIX_LEN
        and len(last_a) < len(first_b)          # must be a strict prefix
    ):
        words_a_original = title_a.split()
        portmanteau = " ".join(words_a_original[:-1]) + " " + title_b if len(words_a_original) > 1 else title_b
        return {
            "type": "prefix",
            "overlap": last_a,
            "portmanteau": portmanteau,
        }

    return None


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
def main(csv_path: str, out_path: str):

    print(f"\n📂  Loading CSV: {csv_path}")
    df = pd.read_csv(csv_path, low_memory=False)
    print(f"    Loaded {len(df):,} rows, {len(df.columns)} columns")
    print(f"    Columns: {list(df.columns)}\n")

    # ── Filter ──
    df = df[df["original_language"] == "en"].copy()
    print(f"✅  English only:       {len(df):,} rows")

    df = df[df["status"] == "Released"].copy()
    print(f"✅  Released only:      {len(df):,} rows")

    df["vote_count"] = pd.to_numeric(df["vote_count"], errors="coerce").fillna(0)
    df = df[df["vote_count"] >= MIN_VOTES].copy()
    print(f"✅  ≥{MIN_VOTES} votes:         {len(df):,} rows")

    df = df.dropna(subset=["title"]).copy()
    df = df[df["title"].str.strip() != ""].copy()
    print(f"✅  Has title:          {len(df):,} rows")

    # ── Sort & rank ──
    df = df.sort_values("vote_count", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1          # 1 = most voted

    # Take top N
    df = df.head(TOP_N).copy()
    print(f"\n🎬  Working set: top {TOP_N:,} films by vote count")
    print(f"    Range: rank 1 ({df.iloc[0]['title']}) → rank {len(df)} ({df.iloc[-1]['title']})\n")

    # ── Build lookup structures ──
    # Index: normalised first word → list of row indices
    first_word_index: dict[str, list[int]] = {}
    for idx, row in df.iterrows():
        tokens = tokenise(str(row["title"]))
        if tokens:
            fw = tokens[0]
            first_word_index.setdefault(fw, []).append(idx)

    films = df.to_dict(orient="index")

    # ── Find portmanteau pairs ──
    print("🔍  Scanning for portmanteau pairs…")
    combos = []

    for idx_a, row_a in tqdm(films.items(), total=len(films), ncols=70):
        title_a = str(row_a["title"])
        tokens_a = tokenise(title_a)
        if not tokens_a:
            continue

        last_word_a = tokens_a[-1]
        if last_word_a in STOP_WORDS:
            continue

        # Candidate titles B: those whose first word == last_word_a (exact)
        # or whose first word starts with last_word_a (prefix)
        candidate_indices = set()

        # Exact match candidates
        if last_word_a in first_word_index:
            candidate_indices.update(first_word_index[last_word_a])

        # Prefix match candidates: iterate all first words that start with last_word_a
        if len(last_word_a) >= MIN_PREFIX_LEN:
            for fw, indices in first_word_index.items():
                if fw != last_word_a and fw.startswith(last_word_a):
                    candidate_indices.update(indices)

        for idx_b in candidate_indices:
            if idx_b == idx_a:
                continue

            row_b = films[idx_b]
            title_b = str(row_b["title"])

            result = find_overlap(title_a, title_b)
            if result is None:
                continue

            # Drop same-franchise / sequel noise
            if is_franchise_pair(title_a, title_b, result["overlap"]):
                continue

            rank_a = int(row_a["rank"])
            rank_b = int(row_b["rank"])
            max_rank = max(rank_a, rank_b)   # combo is only valid if BOTH films are in tier

            # Which tiers does this combo qualify for?
            qualifying_tiers = [t for t in TIERS if max_rank <= t]
            if not qualifying_tiers:
                continue

            combos.append({
                "portmanteau": result["portmanteau"],
                "overlap": result["overlap"],
                "overlap_type": result["type"],
                "clue": "",          # hand-written blended plot description — fill in to make this puzzle playable
                "movie1": {
                    "id":        int(row_a.get("id", 0)),
                    "title":     title_a,
                    "year":      year_from_date(row_a.get("release_date")),
                    "rating":    round(float(row_a.get("vote_average", 0)), 1),
                    "vote_count": int(row_a["vote_count"]),
                    "rank":      rank_a,
                    "posterUrl": poster_url(row_a.get("poster_path")),
                    "genres":    str(row_a.get("genres", "")),
                },
                "movie2": {
                    "id":        int(row_b.get("id", 0)),
                    "title":     title_b,
                    "year":      year_from_date(row_b.get("release_date")),
                    "rating":    round(float(row_b.get("vote_average", 0)), 1),
                    "vote_count": int(row_b["vote_count"]),
                    "rank":      rank_b,
                    "posterUrl": poster_url(row_b.get("poster_path")),
                    "genres":    str(row_b.get("genres", "")),
                },
                "max_rank":          max_rank,
                "qualifying_tiers":  qualifying_tiers,
            })

    # ── Sort by max_rank (best/most famous pairs first) ──
    combos.sort(key=lambda c: c["max_rank"])

    # ── Preserve existing clues if re-running over an existing output ──
    # Build a lookup: portmanteau (lowercased) → existing clue string
    existing_clues: dict[str, str] = {}
    if Path(out_path).exists():
        try:
            existing = json.loads(Path(out_path).read_text())
            for c in existing.get("combos", []):
                if c.get("clue"):
                    existing_clues[c["portmanteau"].lower()] = c["clue"]
            print(f"♻️   Preserving {len(existing_clues):,} existing clue(s) from {out_path}")
        except Exception as e:
            print(f"⚠️   Could not read existing file to preserve clues: {e}")

    for c in combos:
        key = c["portmanteau"].lower()
        if key in existing_clues:
            c["clue"] = existing_clues[key]

    # ── Summary ──
    playable = sum(1 for c in combos if c.get("clue"))
    print(f"\n✨  Found {len(combos):,} portmanteau pairs total")
    print(f"    Playable (have a clue): {playable:,}")
    for tier in TIERS:
        n = sum(1 for c in combos if tier in c["qualifying_tiers"])
        print(f"    Top {tier:>6,}: {n:>6,} combos")

    # ── Write output ──
    out = {
        "meta": {
            "total_combos": len(combos),
            "tiers": TIERS,
            "top_n": TOP_N,
            "min_votes": MIN_VOTES,
            "min_prefix_len": MIN_PREFIX_LEN,
        },
        "combos": combos,
    }

    Path(out_path).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"\n💾  Written to: {out_path}")
    print(f"    File size: {Path(out_path).stat().st_size / 1024:.1f} KB\n")

    # ── Preview top 10 ──
    print("🎞️   Top 10 combos by fame:\n")
    for c in combos[:10]:
        print(f"  [{c['overlap_type']:6}] {c['portmanteau']}")
        print(f"           {c['movie1']['title']} ({c['movie1']['year']}, rank #{c['movie1']['rank']})")
        print(f"         + {c['movie2']['title']} ({c['movie2']['year']}, rank #{c['movie2']['rank']})")
        print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Natalie Portmandeau puzzle data")
    parser.add_argument("--csv", required=True, help="Path to TMDB CSV file")
    parser.add_argument("--out", default="puzzles.json", help="Output JSON path")
    args = parser.parse_args()
    main(args.csv, args.out)
