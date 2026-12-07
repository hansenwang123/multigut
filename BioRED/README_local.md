# BioRED（下载于 2026-12-03）
来源：https://ftp.ncbi.nlm.nih.gov/pub/lu/BioRED/ （NCBI，美国政府作品，公有领域）。论文：Luo et al., Briefings in Bioinformatics 2022, bbac282。
- BioRED/{Train,Dev,Test}.{BioC.JSON,BioC.XML,PubTator}：BIORED.zip 解压得到，600 篇 PubMed 摘要，三种格式内容相同
  - 实体：每个 mention 有字符位置、类型和概念标识（identifier）
  - 关系：标在文献级的两个概念标识之间（entity1、entity2、type、novel），不是标在具体 mention 之间
- BioRED_Annotation_Guideline.pdf：标注指南
- README.txt：NCBI 的说明
- biored_re_source_code.tar：作者的 PubMedBERT 代码（没解压）；biored_re_model.tar（828M 的模型）没有下载
