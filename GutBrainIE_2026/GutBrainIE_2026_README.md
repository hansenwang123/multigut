# GutBrainIE 2026 — Gut–Brain Interplay Information Extraction Collection

> **Research use only. Not a medical device.**
> This collection was developed within the HEREDITARY project for research on biomedical information extraction. It must not be used to diagnose, treat, monitor, or make other decisions about individual patients. Its annotations and any outputs derived from them are not validated clinical recommendations.

## 1. Overview

The **GutBrainIE 2026 collection** provides PubMed article titles and abstracts with biomedical entity and relation annotations for developing and evaluating information extraction systems on the gut–brain axis. It supports GutBrainIE 2026, Task 6 of the BioASQ Lab at CLEF 2026.

The collection covers literature concerning gut microbiota and neurological and mental health conditions, including Alzheimer’s disease, Parkinson’s disease, multiple sclerosis, and amyotrophic lateral sclerosis. Annotations describe entity mentions, their semantic categories and links to biomedical concepts, and relations at both mention and concept levels.

- **Dataset record:** <https://zenodo.org/records/23492330>
- **Release DOI:** <https://doi.org/10.5281/zenodo.23492330>
- **Challenge website:** <https://hereditary.dei.unipd.it/challenges/gutbrainie/2026/>
- **Baseline and evaluation repository:** <https://github.com/MMartinelli-hub/GutBrainIE_2026_Baseline>

## 2. Supported tasks

| Subtask | Task | Expected output |
|---|---|---|
| 6.1.1 | Named Entity Recognition (NER) | Entity mentions identified by category, location (`title` or `abstract`), and character offsets. |
| 6.1.2 | Named Entity Recognition and Disambiguation (NERD) | Recognized entity mentions linked to concept URIs from biomedical reference resources. |
| 6.2.1 | Mention-level Relation Extraction (M-RE) | Relations between specific entity mentions, including their categories and the connecting predicate. |
| 6.2.2 | Concept-level Relation Extraction (C-RE) | Relations between linked concepts, represented by subject URI and category, predicate, and object URI and category. |

See the challenge website and annotation guidelines for the complete task definitions, permitted entity-type combinations, and evaluation requirements.

## 3. Release contents

The Zenodo record contains three downloadable files:

| File | Contents |
|---|---|
| `GutBrainIE_Full_Collection_2026.zip` | Training and development articles and annotations, test articles, and a list of concept URIs. |
| `GutBrainIE_2026_Annotation_Guidelines.pdf` | Annotation instructions, entity categories, relation predicates, and annotation examples. |
| `GutBrainIE_2026_Baseline.zip` | Companion baseline and evaluation code. Consult its own README for software setup and execution. |

The dataset archive contains these directories:

| Path | Contents |
|---|---|
| `Articles/json_format/` | Training and development article metadata and text in JSON. |
| `Articles/csv_format/` | The corresponding article tables, using `|` as the delimiter. |
| `Articles/txt_format/` | The corresponding article tables, using tabs as delimiters. |
| `Annotations/Train/gold_quality/` | Gold training annotations. |
| `Annotations/Train/silver_quality/` | Silver and Silver 2025 training annotations, stored in separate files. |
| `Annotations/Train/bronze_quality/` | Bronze training annotations. |
| `Annotations/Dev/` | Development annotations. |
| `Annotations/uris.csv` | A single-column list of concept URIs. |
| `Test_Data/` | Test articles in JSON, pipe-delimited CSV, and tab-delimited TXT formats. |

Each annotation directory contains `json_format`, `csv_format`, and `txt_format` subdirectories.

**The dataset archive includes test articles but does not include test reference annotations.**

## 4. Collections and splits

The archive contains **5,081 distinct PubMed articles**: 4,921 training articles, 80 development articles, and 80 test articles.

| Split / collection | Documents | Entity mentions | Relations | Annotation provenance |
|---|---:|---:|---:|---|
| Train — Gold | 639 | 20,530 | 8,556 | Expert-curated manual annotations. |
| Train — Silver | 811 | 26,134 | 10,907 | Manual annotations by trained students under expert supervision. |
| Train — Silver 2025 | 499 | 15,275 | 10,616 | Student annotations from the 2025 edition, with automatically generated concept-level annotations. |
| Train — Bronze | 2,972 | 89,987 | 29,692 | Automatically generated annotations without manual revision. |
| Development | 80 | 2,521 | 1,261 | Expert-annotated development data. |
| Test | 80 | — | — | Article text and metadata only in this archive. |

Counts above are computed from the released JSON files. “Relations” counts entries in each document’s `relations` array; the derived `mention_level_relations` and `concept_level_relations` arrays have different counts.

Annotation quality and provenance differ across collections. Report which collections you use for training, model selection, and evaluation. Keep development and test documents separate from training and from resources constructed using their annotations, including entity-linking dictionaries.

## 5. Data format

### JSON

Article and annotation JSON files are dictionaries keyed by PubMed ID (PMID), represented as a string.

Article-only records contain `title`, `author`, `journal`, `year`, and `abstract`. Annotation records contain the following fields:

| Field | Description |
|---|---|
| `metadata` | Article title, author information, journal, publication year, abstract, and annotator identifier. |
| `entities` | Entity mentions with character offsets, text location, surface form, category, and concept URI. |
| `relations` | Relations with subject and object spans, locations, surface forms, categories, URIs, and a predicate. |
| `mention_level_relations` | Relations represented using subject and object surface forms and categories, together with the predicate. |
| `concept_level_relations` | Relations represented using subject and object concept URIs and categories, together with the predicate. |

Entity objects use these exact field names:

```json
{
  "start_idx": 0,
  "end_idx": 9,
  "location": "title",
  "text_span": "Probiotics",
  "label": "dietary supplement",
  "uri": "http://purl.obolibrary.org/obo/NCIT_C93144"
}
```

Offsets are zero-based and use an **inclusive end index**, relative to the field specified by `location`. The example therefore refers to `title[0:10]` in Python. Use `text[start_idx:end_idx + 1]` when inspecting spans, and preserve the original text and markup when interpreting offsets.

Full relation objects use `predicate` and the following argument fields, prefixed with either `subject_` or `object_`: `start_idx`, `end_idx`, `location`, `text_span`, `label`, and `uri`.

The derived `mention_level_relations` representation uses surface forms and categories without offsets. Use the full `relations` array when you need to distinguish individual occurrences of the same surface form.

Annotator identifiers in `metadata.annotator` describe annotation provenance; they are not patient identifiers. Their values include expert identifiers, student-group identifiers, and identifiers for automatically generated annotations.

### CSV and tab-delimited TXT

- Files under `csv_format/`, and `Test_Data/articles_test.csv`, use the pipe character (`|`) as the delimiter.
- Files under `txt_format/`, and `Test_Data/articles_test.txt`, use tabs as delimiters.
- Article metadata is stored separately from the annotation tables; join records using `pmid`.
- Annotation tables are separated into entities, relations, mention-level relations, and concept-level relations.
- **The released entity and full relation CSV/TXT tables omit concept URI columns.** Use JSON for entity-level linking annotations and full relations with URI fields. The concept-level relation tables do contain subject and object URIs.
- `Annotations/uris.csv` is a single-column file headed `uri`.

### Load the collection in Python

After extracting `GutBrainIE_Full_Collection_2026.zip`, set `data_root` to the directory containing `Articles`, `Annotations`, and `Test_Data`:

```python
import json
from pathlib import Path

data_root = Path("/path/to/extracted/collection")

with (data_root / "Annotations/Train/gold_quality/json_format/train_gold.json").open(
    encoding="utf-8"
) as stream:
    gold = json.load(stream)

pmid, document = next(iter(gold.items()))
print("PMID:", pmid)
print("Title:", document["metadata"]["title"])
print("Entities:", len(document["entities"]))
print("Relations:", len(document["relations"]))

with (data_root / "Test_Data/articles_test.json").open(encoding="utf-8") as stream:
    test_articles = json.load(stream)
```

Loading JSON requires only the Python standard library. For tabular data with pandas, use `pd.read_csv(path, sep="|", dtype={"pmid": str})` for the pipe-delimited files, or `sep="\t"` for the tab-delimited files.

## 6. Annotation schema

The collection uses **13 entity categories**, listed below with their exact JSON labels:

| Label | Category |
|---|---|
| `DDF` | Disease, disorder, or finding |
| `anatomical location` | Anatomical location |
| `animal` | Animal |
| `bacteria` | Bacteria |
| `biomedical technique` | Biomedical technique |
| `chemical` | Chemical |
| `dietary supplement` | Dietary supplement |
| `drug` | Drug |
| `food` | Food |
| `gene` | Gene |
| `human` | Human |
| `microbiome` | Microbiome |
| `statistical technique` | Statistical technique |

The **17 relation predicates** are:

`administered`, `affect`, `change abundance`, `change effect`, `change expression`, `compared to`, `impact`, `influence`, `interact`, `is a`, `is linked to`, `located in`, `part of`, `produced by`, `strike`, `target`, and `used by`.

Preserve label spelling, case, and argument direction. Consult the released annotation guidelines for definitions and permitted subject–predicate–object combinations. Concept URIs identify resources used for entity disambiguation; this release does not redistribute the underlying reference vocabularies in full.

## 7. Baselines and evaluation

The companion [baseline repository](https://github.com/MMartinelli-hub/GutBrainIE_2026_Baseline) provides NER, entity-linking, and relation-extraction workflows, together with evaluation and submission-validation utilities. The baseline combines GLiNER/NuNER Zero for NER, dictionary matching and PubMedBERT-based similarity for linking, and ATLOP for relation extraction.

Consult that repository for dependencies, model preparation, inference, prediction formats, and evaluation commands. The [challenge website](https://hereditary.dei.unipd.it/challenges/gutbrainie/2026/) provides the official evaluation protocol and results. Benchmark metrics assess information extraction performance and do not establish clinical validity.

## 8. Intended use and limitations

The collection is intended for biomedical NLP research, including entity recognition, entity linking, relation extraction, and literature-based knowledge graph construction. Intended users include researchers, data scientists, software developers, and clinicians conducting research on scientific literature.

The source documents are PubMed titles and abstracts, rather than individual patient records or full-text articles. The collection reflects the literature retrieval process, publication coverage, and annotation schema. Entity and relation frequencies are uneven, and annotation reliability varies across collections. Bronze annotations and automatically generated concept annotations may contain model errors.

Annotations describe information expressed in publications. A relation does not by itself establish causation, clinical efficacy, or the strength of the underlying evidence. Verify interpretations against the source publication. Performance beyond the collection’s language, domain, and document types requires separate evaluation.

Do not use the collection for individual clinical decisions or decisions about insurance, employment, or access to care. Do not attempt to re-identify annotators by linking pseudonymized identifiers to individuals.

## 9. License and attribution

The Zenodo record licenses this release under the **Creative Commons Attribution 4.0 International license (CC BY 4.0)**: <https://creativecommons.org/licenses/by/4.0/>.

Attribute the dataset and indicate any changes when redistributing or adapting it. Source article texts and external biomedical vocabularies may be subject to their own rights and reuse terms. Consult those terms before redistributing third-party content. Companion software and models remain subject to their applicable licenses.

The research-use notice describes the intended application and clinical limitations; it does not replace or modify the applicable license terms.

## 10. Citation

Please cite the dataset using its [Zenodo record](https://doi.org/10.5281/zenodo.23492330), which provides citation exports for the release. If you use the collection or its benchmark tasks, also cite the task overview:

```bibtex
@inproceedings{BioASQ2026taskGutBrainIE,
  title = {{Overview of GutBrainIE@CLEF 2026: Gut-Brain Interplay Information Extraction}},
  author = {Martinelli, Marco and Bonato, Vanessa and Di Nunzio, Giorgio Maria and Faggioli, Guglielmo and Ferro, Nicola and Irrera, Ornella and Kantz, Benedikt and Marchesin, Stefano and Menotti, Laura and Merlo, Simone and Michelotto, Riccardo and Tussardi, Gaia and Vezzani, Federica and Waldert, Peter and Silvello, Gianmaria},
  year = {2026},
  booktitle = {{CLEF 2026 Working Notes}},
  editor = {Sánchez Salido, Eva and Barrón-Cedeño, Alberto and García Seco de Herrera, Alba and MacAvaney, Sean and Struß, Julia Maria}
}
```

## 11. Contact

For dataset questions, annotation issues, or responsible-use concerns, contact [martinell2@dei.unipd.it](mailto:martinell2@dei.unipd.it). When reporting an annotation issue, include the release DOI, collection, PMID, and relevant fields or spans. For baseline software issues, use the [baseline repository’s issue tracker](https://github.com/MMartinelli-hub/GutBrainIE_2026_Baseline/issues).

## 12. Acknowledgement

Funded by the European Union under grant agreement No 101137074 (HEREDITARY). Views and opinions expressed are however those of the author(s) only and do not necessarily reflect those of the European Union or the European Health and Digital Executive Agency (HaDEA). Neither the European Union nor the granting authority can be held responsible for them.
