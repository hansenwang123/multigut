# -*- coding: utf-8 -*-
r"""Gut mycobiome-disease database - PRISMA prescreen v2.3
Input: ./pubmed1497.txt (PubMed abstract text format, 1497 records)

v2.3 changes (relative to v2.2):
[fix12] PT_INLINE_RE: [^.]* -> [\s\S]{0,60} to allow line breaks; repairs missed
        ". Review." line-wrap patterns (e.g. 42029644)
[fix13] is_review: two extra fallbacks - (a) Springer book-chapter DOIs (10.1007/978-)
        repairs 31732935 etc.; (b) any title containing \breview\b flagged as review
        (prefer false positives; recoverable manually). Reviews in A+B drop 21 -> ~0
[fix14] preprint detection (bioRxiv/medRxiv DOIs) -> repairs 37398134
[fix15] priority reading list excludes preprints; exclusion list exported for manual check
Earlier fixes [fix1]-[fix11] retained (see changelog in repository history).

Outputs: (1) health-check report (2) PRISMA prescreen worksheet CSV (all records)
(3) D-tier salvage worksheet CSV (4) review-miss spot-check CSV
(5) priority close-reading list CSV, P1/P2/P3, preprints excluded
(6) preprint exclusion list CSV (for manual verification)
"""

import re
import csv
from pathlib import Path
from collections import Counter

FOLDER   = Path(r".")
FILENAME = "pubmed1497.txt"

# ============ Parser ============
REC_HEAD    = re.compile(r"^\s*\d{1,5}\.\s")
PMID_RE     = re.compile(r"PMID:?\s*(\d+)")
CITATION_RE = re.compile(r"^(?P<jour>.{4,140}?)\.\s+(?P<year>(?:19|20)\d{2})\b")

NOT_TITLE = re.compile(
    r"^(electronic address|retracted|doi:|PMID"
    r"|\d{2,4}/\S+"
    r"|\d{4}\.\d{4,}"
    r"|[A-Z][a-z]+ [A-Z]{1,3}\(\d\)"
    r"|(?:[A-Z][A-Za-z' -]+\s+){1,3}[A-Z]{1,3}\(\d\)\s*,\s*[A-Z][a-z]+ [A-Z]{1,3}\(\d\)"
    r"|\d{4}\s+[A-Z][a-z]{2}-[A-Z][a-z]{2}"
    r"|\d{1,5}[./]\S+\.(?:\s*Epub|eCollection)"
    r"|\d{1,5}\.\s*doi\.org)"
    r"|^(?:Print |eCollection |Epub |Online ahead |ahead of print|of print|In:\s)"
    r"|^\d{1,6}/\d{4}", re.I)

DATE_LINE = re.compile(r"^(?:19|20)\d{2}\s+[A-Z][a-z]{2,9}\.?\s*(?:\d{1,2}\.?\s*)?$")
EPUB_LINE = re.compile(r"^Epub\b|^Online ahead of print", re.I)
DOI_RE    = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)", re.I)

def read_text(path):
    for enc in ("utf-8-sig", "utf-8", "cp1252", "gb18030"):
        try:
            return path.read_text(encoding=enc), enc
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"cannot decode {path}")

def split_records(text):
    recs, cur = [], None
    for line in text.splitlines():
        if REC_HEAD.match(line):
            if cur is not None:
                recs.append(cur)
            cur = [line]
        elif cur is not None:
            cur.append(line)
    if cur is not None:
        recs.append(cur)
    return ["\n".join(r).strip() for r in recs if r and any(x.strip() for x in r)]

def parse_record(block):
    rec = {"pmid": None, "year": None, "title": "", "journal": "", "doi": None}
    lines = [l.strip() for l in block.splitlines() if l.strip()]
    if not lines:
        return rec
    pmid_idx = None
    for i, l in enumerate(lines):
        m = PMID_RE.search(l)
        if m:
            rec["pmid"] = m.group(1); pmid_idx = i; break
    dm = DOI_RE.search(block)
    if dm:
        rec["doi"] = dm.group(1).rstrip(".,;)")
    head = re.sub(r"^\s*\d{1,5}[.)]\s*", "", lines[0]).strip()
    cm = CITATION_RE.match(head)
    rec["journal"]   = cm.group("jour").strip() if cm else ""
    rec["head_year"] = int(cm.group("year")) if cm else None
    scan_end = pmid_idx if pmid_idx is not None else min(len(lines), 8)
    for l in lines[1:scan_end]:
        if DATE_LINE.match(l):
            rec["year"] = int(l[:4]); break
    if rec["year"] is None:
        rec["year"] = rec["head_year"]
    if rec["year"] is None:
        ym = re.search(r"\b((?:19|20)\d{2})\b", block[:600])
        if ym:
            rec["year"] = int(ym.group(1))
    for l in lines[1:scan_end]:
        t = re.sub(r"^\s*\d{1,5}[.)]\s*", "", l).strip()
        if (CITATION_RE.match(t) or NOT_TITLE.match(t) or DATE_LINE.match(t)
                or EPUB_LINE.match(t) or len(t) < 8):
            continue
        rec["title"] = t; break
    else:
        rec["title"] = head
    rec["raw"] = block
    return rec

def repair_records(parsed):
    out, n_pair, n_frag = [], 0, 0
    i = 0
    while i < len(parsed):
        r = parsed[i]
        if (not r["pmid"] and r["journal"] and i + 1 < len(parsed)
                and parsed[i + 1]["pmid"] and not parsed[i + 1]["journal"]):
            out.append(parse_record(r["raw"] + "\n" + parsed[i + 1]["raw"]))
            n_pair += 1; i += 2; continue
        if out and not r["pmid"] and not r["journal"]:
            out[-1]["raw"] += "\n" + r["raw"]; n_frag += 1; i += 1; continue
        out.append(r); i += 1
    return out, n_pair, n_frag

# ============ Fungus-specific annotation layer ============

FUNGAL = re.compile(
    r"candida|saccharomyc|malassezi|aspergill|cryptococc|clavispora|debaryomyces|"
    r"kazachstania|pichia|trichosporon|geotrichum|alternaria|fusarium|wallemia|"
    r"penicillium|cladosporium|filobasidium|cutaneotrichosporon|candidalysin|"
    r"c\.\s*albicans|mycobiom|mycobiot|fungal|fungi|fungus|yeast", re.I)

SUBDIS = {
    "IBD/Crohn's/UC":        r"inflammatory bowel|crohn|ulcerative colitis|colitis|\bIBD\b",
    "colorectal/intestinal tumors":        r"colorectal|colon (cancer|carcin|adenoma|polyp)|\bCRC\b|intestinal (tumor|neoplas)",
    "pancreatic disease":        r"pancrea|\bPDA\b|pancreatic ductal",
    "liver disease (MASH/ALD/cirrhosis)": r"liver|hepatic|\bMASH\b|\bMASLD\b|NAFLD|NASH|steatohepatitis|cirrhos|alcohol[- ]associated|alcoholic liver|hepatocellular|\bHCC\b",
    "metabolic (T2D/obesity)":        r"diabet|\bT2D\b|obes|metabolic syndrome|insulin resistance|dyslipid|steatosi",
    "neuropsychiatric (PD/AD)":      r"parkinson|alzheimer|neurodegener|multiple sclerosis|gut[- ]brain|depression|depressive|autism spectrum",
    "cardiovascular":                r"cardiovascular|atheroscler|heart failure|myocardial|hypertension|\bstroke\b",
    "kidney disease":                  r"kidney|renal|\bCKD\b|nephro",
    "bone metabolism":                r"osteopor|bone (mineral|loss|metabolism)|\bBMD\b",
    "GVHD/transplant/hematologic":      r"graft|\bGVHD\b|transplant|hematopoietic|\bHSCT\b",
    "allergy/immunology":             r"allerg|asthma|eczema|atopic|immunodeficien|autoimmun",
    "pregnancy/early life":           r"pregnan|infant|neonat|maternal|early life",
    "other gut (SIBO/IBS etc.)":  r"\bSIBO\b|\bIBS\b|irritable bowel|celiac|gastric cancer|barrett|esophag",
    "other cancers (lung/breast etc.)":    r"lung (cancer|tumor)|breast cancer|melanoma|\btumor immun|oncogenes",
}
SUBDIS = [(k, re.compile(v, re.I)) for k, v in SUBDIS.items()]

ITS_M  = re.compile(r"\bITS\b|ITS1|ITS2|internal transcribed spacer", re.I)
S18S_M = re.compile(r"18[sS]\s*r(NA|ibosomal)|\b18S\b", re.I)
CULT_M = re.compile(r"culture|cultivat|isolate[sd]?\b|\bstrain[s]?\b|gnotobiotic", re.I)
WGS_M  = re.compile(r"shotgun|metagenom|whole[- ]genome|\bWGS\b", re.I)
QPCR_M = re.compile(r"qPCR|quantitative PCR|RT-PCR", re.I)

# ---- causal evidence, two tiers ----
CAUSAL_STRICT = re.compile(
    r"gnotobiotic|germ[- ]free|monocoloniz|coloniz(ed|ation) with|reconstitut|"
    r"\bFMT\b|fecal microbiota transplant|fecal transplant|"
    r"knockout|conditional deletion|oral gavage with|inoculat(ed|ion) with", re.I)

CAUSAL_LOOSE = re.compile(
    r"ameliorat|exacerbat|aggravat|attenuat|causal|driv(e|es|en)|"
    r"protective (effect|role)|therapeutic (effect|efficacy|potential)|in vivo", re.I)

DIFF_AB = re.compile(
    r"enriched|depleted|differential(ly)? (abundan|enrich)|altered (the )?(gut )?(fungal|mycobi|microbiot)|"
    r"dysbiosis|increased (the )?(relative )?abundance|decreased (the )?(relative )?abundance|"
    r"higher (abundance|prevalence)|lower (abundance|prevalence)", re.I)

HUMAN  = re.compile(r"patient|cohort|participant|volunteer|humans\b|clinical (study|trial|sample)|subjects", re.I)
ANIMAL = re.compile(r"\bmice\b|\bmouse\b|murine|\brats?\b|c57bl|zebrafish|\bdrosophila\b|germ[- ]free", re.I)

INFECT = re.compile(r"candidemia|invasive candidiasis|invasive aspergillosis|cryptococcal meningitis|"
                    r"opportunistic (fungal|infection)|nosocomial", re.I)

# ---- [fix14] preprint detection ----
PREPRINT_RE = re.compile(r"10\.1101/|bioRxiv|medRxiv", re.I)

# ---- review detection (multi-level) ----
# tier 1: publication type at PMID line end [fix12: allows line breaks]
PT_INLINE_RE = re.compile(
    r"(?:Free PMC article|Free article|No abstract available|Free Books & Documents)"
    r"[\s\S]{0,60}?\.\s*(?:Review|Meta-Analysis|Published Erratum|Retraction)\b"
    r"|\.\s*(?:Review|Meta-Analysis)\.\s*$", re.I | re.M)
# tier 2: publication type on its own line
PT_STANDALONE_RE = re.compile(
    r"^\s*(?:Review|Meta-Analysis|Published Erratum|Retracted Publication)\s*\.?\s*$",
    re.I | re.M)
# tier 3: title level
TITLE_REVIEW_RE = re.compile(
    r"^(?:review article|narrative review|mini review|minireview|systematic review|"
    r"scoping review|meta-analysis|review)\b\s*[:：]"
    r"|\ba (?:narrative |systematic |scoping |mini-?)?review\b|\breview of\b"
    r"|^(?:publisher correction|author correction|editorial)\b"
    r"|\bcorrigendum\b|\berratum\b", re.I)
# tier 4: review journal-name fallback
REVIEW_JOURNAL_RE = re.compile(
    r"Nat Rev|Nature Rev|Annu Rev|Crit Rev|Clin Microbiol Rev|Curr Opin|"
    r"Trends (Immunol|Microbiol|Endocrinol|Pharmacol|Mol Med|Cell Biol|Mol Biol|Gastroenterol)|"
    r"Semin (Immunopathol|Liver Dis|Gastrointest|Arthritis|Immunol)|"
    r"Microbiol Spectr|mSphere of Influence|Discov Med|Drug Discov Today", re.I)
# tier 5: book chapters
BOOK_RE = re.compile(r"^In:\s|GeneReviews|StatPearls|NCBI Bookshelf", re.I)
# tier 6 [fix13]: Springer book-chapter DOI
BOOK_DOI_RE = re.compile(r"^10\.1007/978-", re.I)

def is_review(rec):
    t = rec["title"] or ""
    return bool(PT_INLINE_RE.search(rec["raw"])
                or PT_STANDALONE_RE.search(rec["raw"])
                or TITLE_REVIEW_RE.search(t)
                or REVIEW_JOURNAL_RE.search(rec["journal"])
                or BOOK_RE.search(t)
                or BOOK_DOI_RE.search(rec["doi"] or "")      # [fix13a]
                or re.search(r"\breview\b", t, re.I))         # [fix13b] final fallback; prefer false positives

def label(rec):
    full = rec["title"] + " " + rec["raw"]
    d = {}
    d["disease_subtype"]      = ";".join(name for name, pat in SUBDIS if pat.search(full))
    d["fungal_hit"]      = "yes" if FUNGAL.search(full) else "no"
    d["human"]          = "yes" if HUMAN.search(full) else "no"
    d["animal"]          = "yes" if ANIMAL.search(full) else "no"
    d["ITS"]           = "yes" if ITS_M.search(full) else "no"
    d["18S"]           = "yes" if S18S_M.search(full) else "no"
    d["culture/isolates"]     = "yes" if CULT_M.search(full) else "no"
    d["metagenomics"]       = "yes" if WGS_M.search(full) else "no"
    d["qPCR"]          = "yes" if QPCR_M.search(full) else "no"
    d["differential abundance"]       = "yes" if DIFF_AB.search(full) else "no"
    d["causal-L1 (strict)"] = "yes" if CAUSAL_STRICT.search(full) else "no"
    d["causal-L2 (loose)"] = "yes" if CAUSAL_LOOSE.search(full) else "no"
    d["review/meta-analysis"]     = "yes" if is_review(rec) else "no"
    d["infection type"]        = "yes" if INFECT.search(full) else "no"
    d["preprint"]        = "yes" if PREPRINT_RE.search(full) else "no"   # [fix14]
    if d["differential abundance"] == "yes" and d["fungal_hit"] == "yes" and d["disease_subtype"]:
        d["readiness"] = "A-extraction-ready"
    elif d["differential abundance"] == "yes" and d["fungal_hit"] == "yes":
        d["readiness"] = "B-needs-full-text-check"
    elif d["differential abundance"] == "yes":
        d["readiness"] = "C-possibly-no-structured-data"
    else:
        d["readiness"] = "D-observational"
    return d

# ============ Main ============
def main():
    R = ["=" * 66, "gut mycobiome-disease PRISMA prescreen report v2.3", "=" * 66]

    p = FOLDER / FILENAME
    if not p.exists():
        raise SystemExit(f"!! missing file {p}")

    text, enc = read_text(p)
    R.append(f"file: {FILENAME} | encoding: {enc}")

    parsed = [parse_record(b) for b in split_records(text)]
    recs, n_pair, n_frag = repair_records(parsed)
    n = len(recs)
    for r in recs:
        r["labels"] = label(r)

    R.append(f"parsed {n} records (pair-repaired {n_pair}, fragment-merged {n_frag})")
    if n < 1400:
        R.append(f"⚠️ expected 1497, parsed {n}; spot-check the failed blocks")

    pmids = [r["pmid"] for r in recs if r["pmid"]]
    dup = [k for k, v in Counter(pmids).items() if v > 1]
    R.append(f"unique PMIDs: {len(set(pmids))}/{n} | duplicate PMIDs: {len(dup)} records"
             + (f" e.g. {dup[:5]}" if dup else ""))

    no_year = [r["pmid"] for r in recs if not r["year"]]
    R.append(f"missing year: {len(no_year)} records" + (f" e.g. {no_year[:5]}" if no_year else ""))
    yrs = Counter(r["year"] for r in recs if r["year"])
    R.append("year: " + ", ".join(f"{y}({c})" for y, c in sorted(yrs.items()) if c))

    sub_c = Counter()
    for r in recs:
        if r["labels"]["disease_subtype"]:
            sub_c.update(r["labels"]["disease_subtype"].split(";"))
    R.append("\n▍Top 15 disease subtypes:")
    for k, c in sub_c.most_common(15):
        R.append(f"  {k:<26} {c:>5}")

    def cnt(key):
        return sum(1 for r in recs if r["labels"][key] == "yes")

    R.append("\n▍Annotation statistics:")
    R.append(f"  fungal_hit {cnt('fungal_hit'):>5} ({cnt('fungal_hit')/n*100:.0f}%)")
    R.append(f"  human studies {cnt('human'):>5} ({cnt('human')/n*100:.0f}%) | "
             f"animal studies {cnt('animal'):>5} ({cnt('animal')/n*100:.0f}%)")
    R.append(f"  ITS {cnt('ITS')} | 18S {cnt('18S')} | culture/isolates {cnt('culture/isolates')} | "
             f"metagenomics {cnt('metagenomics')} | qPCR {cnt('qPCR')}")
    R.append(f"  causal-L1 (strict) {cnt('causal-L1 (strict)')} | causal-L2 (loose) {cnt('causal-L2 (loose)')} | "
             f"infection type {cnt('infection type')} | review/meta-analysis {cnt('review/meta-analysis')} | "
             f"preprint {cnt('preprint')} ← added in [fix14]")

    cc = Counter(r["labels"]["readiness"] for r in recs)
    R.append("\n▍Readiness distribution:")
    for k in ["A-extraction-ready", "B-needs-full-text-check", "C-possibly-no-structured-data", "D-observational"]:
        if cc.get(k):
            R.append(f"  {k:<20} {cc[k]:>5} ({cc[k]/n*100:.1f}%)")

    # extractable literature pool
    A = [r for r in recs if r["labels"]["readiness"].startswith("A")]
    B = [r for r in recs if r["labels"]["readiness"].startswith("B")]
    ab_pool = [r for r in A + B if r["labels"]["review/meta-analysis"] == "no"]
    ab_human = [r for r in ab_pool if r["labels"]["human"] == "yes"]
    ab_l1 = [r for r in ab_pool if r["labels"]["causal-L1 (strict)"] == "yes"]
    ab_l1_human = [r for r in ab_l1 if r["labels"]["human"] == "yes"]
    R.append("\n▍★ Extractable pool (A+B, non-review)")
    R.append(f"  A+B non-review: {len(ab_pool)} records")
    R.append(f"    human studies among them: {len(ab_human)} records")
    R.append(f"    causal-L1 (strict) among them: {len(ab_l1)} records ← top of the evidence pyramid")
    R.append(f"    human ∩ causal-L1 (strict) among them: {len(ab_l1_human)} records ← first priority for close reading")

    rv_pool = [r for r in A + B if r["labels"]["review/meta-analysis"] == "yes"]
    R.append(f"\n  reviews in A+B pool: {len(rv_pool)} records(should be ~0 after [fix13]; if >5, report the PMIDs)")
    if rv_pool:
        for r in rv_pool[:10]:
            R.append(f"    - {r['pmid']} {r['title'][:70]}")

    # -- PRISMA prescreen worksheet (all records) --
    csvp = FOLDER / "gut_fungal_PRISMA_prescreen_worksheet_v2.3.csv"
    with open(csvp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["PMID", "year", "journal", "DOI", "disease_subtype", "fungal_hit",
                    "human", "animal", "ITS", "18S", "culture/isolates", "metagenomics", "qPCR",
                    "differential abundance", "causal-L1 (strict)", "causal-L2 (loose)",
                    "review/meta-analysis", "preprint", "infection type", "readiness", "title"])
        order = {"A": 0, "B": 1, "C": 2, "D": 3}
        for r in sorted(recs, key=lambda x: (order.get(x["labels"]["readiness"][0], 9),
                                             x["year"] or 9999)):
            d = r["labels"]
            w.writerow([r["pmid"], r["year"], r["journal"], r["doi"], d["disease_subtype"],
                        d["fungal_hit"], d["human"], d["animal"], d["ITS"], d["18S"],
                        d["culture/isolates"], d["metagenomics"], d["qPCR"],
                        d["differential abundance"], d["causal-L1 (strict)"], d["causal-L2 (loose)"],
                        d["review/meta-analysis"], d["preprint"], d["infection type"], d["readiness"], r["title"]])

    # -- D-tier salvage worksheet --
    d_salvage = [r for r in recs
                 if r["labels"]["readiness"].startswith("D")
                 and r["labels"]["fungal_hit"] == "yes"
                 and r["labels"]["disease_subtype"]
                 and r["labels"]["review/meta-analysis"] == "no"]
    csvd = FOLDER / "gut_fungal_D_salvage_manual_review_v2.3.csv"
    with open(csvd, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["PMID", "year", "disease_subtype", "human", "animal", "title", "manual review (yes/no)"])
        for r in sorted(d_salvage, key=lambda x: x["year"] or 9999):
            d = r["labels"]
            w.writerow([r["pmid"], r["year"], d["disease_subtype"], d["human"], d["animal"],
                        r["title"], ""])

    # -- review-miss spot-check --
    susp = [r for r in recs
            if r["labels"]["review/meta-analysis"] == "no"
            and re.search(r"\breview\b|\berratum\b|\bcorrigendum\b", r["title"] or "", re.I)]
    csvs = FOLDER / "gut_fungal_review_miss_spotcheck_v2.3.csv"
    with open(csvs, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["PMID", "year", "readiness", "title"])
        for r in sorted(susp, key=lambda x: x["year"] or 9999):
            w.writerow([r["pmid"], r["year"], r["labels"]["readiness"], r["title"]])

    # -- priority close-reading list ([fix15] excludes preprints) --
    csvh = FOLDER / "gut_fungal_priority_reading_list_v2.3.csv"
    excluded = []
    with open(csvh, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["priority", "PMID", "year", "disease_subtype", "human", "animal",
                    "ITS", "culture/isolates", "metagenomics", "causal-L1 (strict)", "causal-L2 (loose)",
                    "DOI", "title"])
        tier1 = [r for r in ab_pool if r["labels"]["causal-L1 (strict)"] == "yes"
                 and r["labels"]["human"] == "yes"]
        tier2 = [r for r in ab_pool if r["labels"]["causal-L1 (strict)"] == "yes"
                 and r["labels"]["human"] == "no"]
        tier3 = [r for r in ab_pool if r["labels"]["causal-L1 (strict)"] == "no"
                 and r["labels"]["causal-L2 (loose)"] == "yes"
                 and r["labels"]["human"] == "yes"]
        t1 = t2 = t3 = 0
        for tier, pool in ((1, tier1), (2, tier2), (3, tier3)):
            for r in sorted(pool, key=lambda x: x["year"] or 9999):
                if r["labels"]["preprint"] == "yes":            # [fix15] exclude preprints
                    excluded.append((f"P{tier}", r))
                    continue
                d = r["labels"]
                w.writerow([f"P{tier}", r["pmid"], r["year"], d["disease_subtype"],
                            d["human"], d["animal"], d["ITS"], d["culture/isolates"],
                            d["metagenomics"], d["causal-L1 (strict)"], d["causal-L2 (loose)"],
                            r["doi"], r["title"]])
                if tier == 1: t1 += 1
                elif tier == 2: t2 += 1
                else: t3 += 1
        R.append(f"\n▍Priority close-reading list (preprints excluded): P1={t1} | P2={t2} | P3={t3}")
        R.append(f"▍Preprints excluded: {len(excluded)} records "
                 + ("e.g. " + ", ".join(f"{r['pmid']}" for _, r in excluded[:5]) if excluded else ""))

    # -- preprint exclusion list (manual check; published versions may have PMIDs) --
    csve = FOLDER / "gut_fungal_preprint_exclusion_list_v2.3.csv"
    with open(csve, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["priority", "PMID", "year", "DOI", "title", "remarks (look up published PMID)"])
        for tier, r in excluded:
            w.writerow([tier, r["pmid"], r["year"], r["doi"], r["title"], ""])
    R.append(f"  → look up published PMIDs on PubMed and merge preprints into the reading pool")

    R.append(f"\n▍D-tier salvage worksheet: {len(d_salvage)} exported")
    R.append(f"▍Review-miss spot-check: {len(susp)} exported")

    report = "\n".join(R)
    print(report)
    (FOLDER / "gut_fungal_PRISMA_prescreen_report_v2.3.txt").write_text(report, encoding="utf-8", errors="replace")
    print(f"\nreport saved to: gut_fungal_PRISMA_prescreen_report_v2.3.txt")
    print(f"PRISMA prescreen worksheet saved to: {csvp.name}")
    print(f"D-tier salvage worksheet saved to: {csvd.name}")
    print(f"review-miss spot-check saved to: {csvs.name}")
    print(f"priority reading list saved to: {csvh.name}")
    print(f"preprintexclusion list saved to: {csve.name}")

main()
