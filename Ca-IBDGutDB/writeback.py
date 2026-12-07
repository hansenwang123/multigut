#!/usr/bin/env python3
r"""writeback.py - representative batch writeback with anchor assertions.

Demonstrates the writeback step of the curation pipeline: an external batch of
updates (here: publication-year / journal enrichment keyed by PMID) is merged
into the curated master table under an assertion gate:

  1. anchor assertions on the table BEFORE writing (row count, confirmed count,
     direction x mechanism quadrant counts);
  2. two-way gap check between the update batch and the table PMIDs;
  3. write to a NEW file (the original is left untouched);
  4. anchor assertions re-run on the freshly written file.

Usage:
  python writeback.py                -> verification-only mode (anchors + summary)
  python writeback.py updates.csv    -> apply updates; CSV columns:
                                        pmid,publication_year,journal
"""
import csv, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
TABLE = HERE / "Ca-IBDGutDB_v3.2_curated_table.csv"
CONFIRMED, ROWS_EXPECTED = 784, 1865
QUAD = {("yes", "decrease"): 121, ("yes", "enrichment"): 151, ("yes", "mechanistic"): 154}  # anchor quadrants

def anchor(rows, tag):
    ok = len(rows) == ROWS_EXPECTED
    conf = [r for r in rows if r["curation_status"] == "confirmed"]
    ok = ok and len(conf) == CONFIRMED
    quad = Counter((r["mechanistic_marker"], r["association_direction"]) for r in conf)
    ok = ok and sum(quad.values()) == CONFIRMED
    for k, v in QUAD.items():
        ok = ok and quad[k] == v
    print(f"[anchor:{tag}] {'ALL GREEN' if ok else 'ASSERTION FAILED - ABORT'}")
    if not ok:
        print(f"  rows={len(rows)} confirmed={len(conf)} quad={dict(quad)}")
        sys.exit(1)

rows = list(csv.DictReader(open(TABLE, encoding="utf-8", newline="")))
anchor(rows, "loaded")
if len(sys.argv) < 2:
    print("[mode] verification-only (no updates file given). Done.")
    sys.exit(0)
upd = list(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig", newline="")))
base = {r["pmid"] for r in rows}
umap = {u["pmid"]: u for u in upd}
missing = sorted(base - set(umap)); extra = sorted(set(umap) - base)
print(f"[gap] table PMIDs={len(base)} | not in batch: {len(missing)} | batch-only: {extra if extra else 0}")
out = HERE / "Ca-IBDGutDB_v3.2_curated_table.updated.csv"
for r in rows:
    u = umap.get(r["pmid"])
    if u:
        r["publication_year"] = u["publication_year"] or r["publication_year"]
        r["journal"] = u["journal"] or r["journal"]
with open(out, "w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
rows2 = list(csv.DictReader(open(out, encoding="utf-8", newline="")))
anchor(rows2, "reloaded")
print(f"[done] written: {out.name}")
