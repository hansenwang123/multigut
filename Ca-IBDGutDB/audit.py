#!/usr/bin/env python3
"""Read-only integrity audit for Ca-IBDGutDB v3.2.
Run inside the dataset folder:  python audit.py
Exits non-zero on the first failed assertion."""
import csv, re, sys
from pathlib import Path
HERE = Path(__file__).parent
fails = []
def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name + (f"  [{detail}]" if not cond and detail else ""))
    if not cond: fails.append(name)
rows = list(csv.DictReader(open(HERE/"Ca-IBDGutDB_v3.2_curated_table.csv", encoding="utf-8", newline="")))
check("curated table has 1865 rows", len(rows)==1865, str(len(rows)))
ids = [r["entry_id"] for r in rows]
check("entry_id unique", len(set(ids))==len(ids))
check("entry_id format E####", all(re.fullmatch(r"E\d{4}", i) for i in ids))
check("confirmed entries == 784", sum(1 for r in rows if r["curation_status"]=="confirmed")==784)
DOM = {
 "association_direction":{"decrease","enrichment","no association","undetermined","mechanistic"},
 "mechanistic_marker":{"yes","no","?"},
 "evidence_type":{"human","human+animal model","in vitro","animal","animal model","unannotated"},
 "curation_status":{"confirmed","excluded-data defect","excluded-methodological mention",
   "excluded-no association","excluded-negative detection","excluded-objective statement",
   "excluded-bacterial abbreviation mismatch","excluded-background mention","excluded-duplicate"},
 "confidence":{"","medium","high","high (manual)"},
 "taxon_level":{"","genus","species (known)","species (not in dictionary, pending check)"},
 "source":{"","PDF","XML"},"priority":{"","?","P1","P2","P3"},"evidence_grade":{"","?","A","B","C"}}
for col,dom in DOM.items():
    bad = sorted({r[col] for r in rows} - dom)
    check(f"{col}: controlled vocabulary", not bad, str(bad))
check("61 unique supporting PMIDs", len({r["pmid"] for r in rows})== 61)
check("verbatim excerpt non-empty in all confirmed rows",
      all(r["verbatim_excerpt"].strip() for r in rows if r["curation_status"]=="confirmed"))
empty_excl = sum(1 for r in rows if not r["verbatim_excerpt"].strip() and r["curation_status"]!="confirmed")
print(f"info: empty excerpts among excluded rows: {empty_excl} (by design)")
cases = list(csv.DictReader(open(HERE/"Ca-IBDGutDB_v3.2_curation_cases.csv", encoding="utf-8", newline="")))
check("curation cases == 21", len(cases)==21, str(len(cases)))
check("case_id sequence 1..21", [c["case_id"] for c in cases]==[str(i) for i in range(1,22)])
zh_note = sum(1 for r in rows if re.search(r"[\u4e00-\u9fff]", r["curation_note"]))
print(f"\ninfo: curation_note kept verbatim in Chinese (design decision): {zh_note} rows")
print()
if fails: print(f"AUDIT FAILED: {len(fails)} check(s)"); sys.exit(1)
print("AUDIT PASSED: all integrity checks OK")
