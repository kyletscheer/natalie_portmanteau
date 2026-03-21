"""
overlap_frequency.py
====================
Prints a ranked table of overlap word frequency across all combos in puzzles.json.
Useful for spotting franchise-internal words and other low-quality overlaps to block.

Usage:
    python overlap_frequency.py
    python overlap_frequency.py --json puzzles.json
    python overlap_frequency.py --tier 1000          (filter to a specific tier)
    python overlap_frequency.py --min-count 5        (only show words with 5+ combos)
    python overlap_frequency.py --show-examples      (print example portmanteaux per word)
    python overlap_frequency.py --csv overlaps.csv   (also write a CSV)
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def main(json_path: str, tier: int | None, min_count: int, show_examples: bool, csv_path: str | None):
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    combos = data.get("combos", [])

    # ── Optional tier filter ──────────────────────────────────────────────────
    if tier:
        combos = [c for c in combos if tier in (c.get("qualifying_tiers") or [])]
        tier_label = f"top {tier:,}"
    else:
        tier_label = "all tiers"

    print(f"Analysing {len(combos):,} combos ({tier_label})\n")

    # ── Count overlaps ────────────────────────────────────────────────────────
    counts       = Counter()
    playable     = Counter()   # overlap word → number that have a clue
    overlap_type = defaultdict(Counter)  # word → {exact: N, prefix: N}
    examples     = defaultdict(list)     # word → [portmanteau, ...]

    for c in combos:
        word = (c.get("overlap") or "").lower().strip()
        if not word:
            continue
        counts[word] += 1
        if (c.get("clue") or "").strip():
            playable[word] += 1
        otype = c.get("overlap_type", "exact")
        overlap_type[word][otype] += 1
        if len(examples[word]) < 3:
            examples[word].append(c.get("portmanteau", ""))

    # ── Build rows ────────────────────────────────────────────────────────────
    rows = []
    for word, count in counts.most_common():
        if count < min_count:
            continue
        p = playable[word]
        ex = exact_count = overlap_type[word].get("exact", 0)
        pr = overlap_type[word].get("prefix", 0)
        otype_str = "exact" if pr == 0 else ("prefix" if ex == 0 else "both")
        rows.append({
            "overlap":      word,
            "combos":       count,
            "playable":     p,
            "type":         otype_str,
            "exact":        ex,
            "prefix":       pr,
            "examples":     examples[word],
        })

    if not rows:
        print("No overlaps found.")
        return

    # ── Print table ───────────────────────────────────────────────────────────
    col_w = max(len(r["overlap"]) for r in rows)
    col_w = max(col_w, 10)

    header = (
        f"{'OVERLAP':<{col_w}}  {'COMBOS':>7}  {'PLAYABLE':>8}  "
        f"{'TYPE':<7}  {'EXACT':>6}  {'PREFIX':>7}"
    )
    print(header)
    print("─" * len(header))

    for r in rows:
        playable_str = str(r["playable"]) if r["playable"] else "·"
        line = (
            f"{r['overlap']:<{col_w}}  {r['combos']:>7,}  {playable_str:>8}  "
            f"{r['type']:<7}  {r['exact']:>6,}  {r['prefix']:>7,}"
        )
        print(line)
        if show_examples:
            for ex in r["examples"]:
                print(f"  {'':>{col_w}}    e.g. {ex}")

    print(f"\n{'─' * len(header)}")
    print(f"{'TOTAL':<{col_w}}  {sum(r['combos'] for r in rows):>7,}  "
          f"{sum(r['playable'] for r in rows):>8}  "
          f"{'':7}  "
          f"{sum(r['exact'] for r in rows):>6,}  "
          f"{sum(r['prefix'] for r in rows):>7,}")
    print(f"\n{len(rows)} distinct overlap words shown (min count: {min_count})")

    # ── Heuristic flags ───────────────────────────────────────────────────────
    print("\n── Possible franchise-internal words to review ─────────────────────────")
    franchise_suspects = [
        r for r in rows
        if r["combos"] >= 4 and r["playable"] == 0
    ]
    if franchise_suspects:
        for r in franchise_suspects[:20]:
            exs = ", ".join(r["examples"][:2])
            print(f"  '{r['overlap']}'  ({r['combos']} combos, 0 playable)  e.g. {exs}")
    else:
        print("  None flagged.")

    # ── CSV output ────────────────────────────────────────────────────────────
    if csv_path:
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["overlap","combos","playable","type","exact","prefix","examples"])
            writer.writeheader()
            for r in rows:
                writer.writerow({**r, "examples": " | ".join(r["examples"])})
        print(f"\nCSV written: {csv_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Show overlap word frequency table")
    parser.add_argument("--json",          default="puzzles.json", help="Path to puzzles.json")
    parser.add_argument("--tier",          type=int, default=None, help="Filter to tier (100/500/1000/10000)")
    parser.add_argument("--min-count",     type=int, default=2,    help="Only show words with this many combos (default 2)")
    parser.add_argument("--show-examples", action="store_true",    help="Print example portmanteaux per word")
    parser.add_argument("--csv",           default=None,           help="Also write results to a CSV file")
    args = parser.parse_args()
    main(args.json, args.tier, args.min_count, args.show_examples, args.csv)
