# Ca-IBDGutDB v3.2

A manually curated database of gut mycobiome-disease associations. Each record is a
triplet: fungal taxon x disease x (association direction / mechanistic marker /
evidence type), with full traceability to source literature.

## Scale
- 1,865 curated entries, of which 784 confirmed associations
- 61 supporting publications (PubMed search snapshot, MD5 prefix cda60c04a100,
  search date 2026-10-03, 1,077 hits)
- 21 curation cases (case 3 is an engine-level integrity constraint)

## Files
| File | Content |
|---|---|
| Ca-IBDGutDB_v3.2_curated_table.csv | curated master table (1,865 entries) |
| Ca-IBDGutDB_v3.2_curation_cases.csv | 21 curation cases (rule definitions) |
| prescreen.py | PRISMA-style prescreening of PubMed abstracts (keyword scoring) |
| writeback.py | representative case-rule batch writeback script |
| audit.py | read-only integrity audit (assertion gate; non-zero exit on failure) |
| checksums.md5 | MD5 checksums of all files |
| LICENSE.txt | CC-BY 4.0 license |

## Pipeline
prescreen.py (title/abstract keyword scoring, PRISMA-style triage) -> interactive
curation applying the 21 curation cases (representative batch writeback:
writeback.py) -> audit.py (read-only assertion gate).

## Field notes
- curation_note: free-text remarks recorded verbatim in Chinese during curation;
  all controlled-vocabulary fields and verbatim excerpts are in English.
- entry_id values (E####) are stable record identifiers.

## Citation
DOI: 10.5281/zenodo.23114822
Contact: [corresponding author email]

## License
CC-BY 4.0
