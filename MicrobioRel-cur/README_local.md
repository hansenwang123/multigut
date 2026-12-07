# MicrobioRel-cur（下载于 2026-12-03）
来源：git clone https://github.com/Stan8/MicrobioRel-dataset （commit 8ec7bad）。论文：bioRxiv 10.1101/2025.08.03.666357。
- unmasked_data/{train,dev,test}_df.csv：每行一对实体（段落原文、两端实体的位置/类型、relation_type）
- masked_data/{train,validation,test}.csv：实体替换成 @Type$ 的分类格式
- export_data.json：Label Studio 原始导出（262 个段落任务）
