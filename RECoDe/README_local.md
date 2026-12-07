# RECoDe（下载于 2026-12-03）
来源：Zenodo 记录 19050554（v1.0，2026-03-16，DOI 10.5281/zenodo.19050554，CC BY-NC 4.0）。三个文件的 MD5 和 Zenodo 标注的一致。
论文：Relation extraction for diet, non-communicable disease and biomarker associations (RECoDe): a CoDiet study（bioRxiv 10.64898/2026.03.03.709244）。
- train.jsonl / val.jsonl：每行一对实体。字段：pmc_id、original_text（句子）、type（10 种关系之一）、Node1/Node2 的 str、type、offset、length（offset 是句内字符位置）
- test_public.jsonl：同上但没有 type，多一个 rel_id；测试集标签不公开，在 Codabench 上评测（competitions/14960）
- github/：git clone --depth 1 https://github.com/omicsNLP/RECoDe （commit 4d359ff），作者的代码和评测脚本
