# evore：prompt 和 memory 自进化的关系抽取框架

设计和取舍见 [DESIGN.md](DESIGN.md)；架构、训练流程和实验设置见 [EXPERIMENT.md](EXPERIMENT.md)；各数据集的结果（标明所用模型）见 [结果汇总.md](../results_new/结果汇总.md)。这里只写怎么用和现在做到哪一步。

三个 agent：Extractor 做题；Verifier 拿着标准答案批改（只在训练时）；Reflector 读两者的交互过程，改写 instruction（Extractor 的 prompt）、往 memory 里存案例（只在训练时）。
不微调大模型，学到的东西只有 instruction 和 memory 两样。只用 Python 标准库（3.10 以上）。

## 结构

```
framework_new/
  .env                 接口地址、key、模型名（不要外传）
  specs/<数据集>.json   数据集规格：任务形式、实体类型、关系类型、允许的类型组合
  evore/
    data.py            统一的数据格式（Item / Entity）和六个数据集的加载
    llm.py             OpenAI 兼容接口、回复缓存、限速、用量统计、离线 mock（从旧框架搬来）
    instruction.py     instruction：由规格生成 v0，版本管理，被拒改写的记录
    memory.py          案例 memory：存储和按相似度检索
    agents.py          Extractor、Verifier、Reflector 和它们的提示词
    evaluate.py        打分和区间
    train.py           预测和训练回路
    cli.py             命令行
```

## 命令

都在 `framework_new/` 下执行。

```bash
python3 -m evore datasets
```

列出六个数据集和规模，不调用模型。

```bash
python3 -m evore train --dataset midred --name run1
```

训练。中断后用同样的命令续跑。常用参数：`--batch-size`（每步几条，默认 8）、`--epochs`（默认 2）、`--max-steps`（这次只跑几步）、
`--valid-limit N`（只用验证集前 N 条，省调用但更不稳）、`--min-delta`（保留门槛，默认 0.003）、`--patience`（默认 6）、`--k-cases`（每条文本检索几条案例，默认 4）、
`--hint-rounds 0`（不做提示后重答）、`--no-review`（不要 Verifier 的批改意见）、`--trace`（把每次调用的提示词和回复写进 trace.jsonl）。
`--select-on test`（训练池全部用于更新，测试集决定改写的去留；2026-12-06 起新运行的默认）或 `--select-on valid`（留出验证集，`main4` 的做法）。

```bash
MODEL=claude-haiku-5-5 EFFORT=medium NAME=testsel1 bash scripts/run_testsel.sh
```

2026-12-06 起的正式跑法：六个数据集一个接一个，每个先训练（`--select-on test`），再在测试集上评测 v0 和最终版本。

- `MODEL`、`EFFORT`（推理强度）、`NAME`（运行名）不写时就是上面这三个值；`DATASETS="midred biored"` 只跑其中几个；`WORKERS` 是并发数，默认 12。
- 换模型只写这些环境变量，不用改 `.env`。结果写到 `results_new/<MODEL>_<EFFORT>/`。
- 放到后台并留日志：`setsid nohup bash scripts/run_testsel.sh >> ../results_new/claude-haiku-5-5_medium/testsel1.log 2>&1 &`。
- 接口额度用完时脚本会停下，运行已保存；额度恢复后重跑同一条命令，从断点继续。同一个运行不要同时启动两份。
- `--max-steps` 按每次启动计数，不是整个运行的总步数。脚本里只有 MiDRED 设了 `--max-steps 30`：它中断后直接重跑脚本，会再跑最多 30 步。要保持总共 30 步，续跑时手动执行训练命令，把 `--max-steps` 写成 30 减去已完成的步数。
- `scripts/run_all.sh` 是 `main4` 用的旧脚本，带 `--valid-limit`、不带 `--select-on`。现在用它开新运行会按默认值走新切分，`--valid-limit` 变成只取测试集前 N 条；要复现旧切分，在命令末尾加 `--select-on valid`。

```bash
python3 -m evore eval --dataset midred --name run1 --split test
```

评测。`--version N` 指定 instruction 版本（默认最新；`--version 0` 就是起点）；`--no-memory` 不带案例；`--limit N` 只测前 N 条；`--split valid` 测验证集。
运行名下没有训练结果时，用的是 v0 和空 memory。

```bash
python3 -m evore show --dataset midred --name run1 --text
```

列出各版本的验证集分数和改动；加 `--text` 打印 instruction 本身。

`--llm mock` 不调用模型，只检查流程能不能走通（答案是固定的假答案，分数没有意义）。

## 结果存在哪

```
results_new/
  结果汇总.md                各数据集的测试结果，标明模型
  <模型>/                    模型名加推理强度，如 deepseek-v4.1-flash_low；不同模型的结果不放在一起
    <运行名>.log             顺序训练的输出
    <数据集>/
      训练记录.md            每次训练、评测自动追加一条：命令、模型、数据切分、设置、过程、调用量
      <运行名>/
        instruction.json     所有版本和被拒的改写
        instructions/v0.txt… 各版本的纯文本
        memory.json          案例
        log.jsonl            每步一行：分数、错误数、Reflector 的分析和改动、验证集前后分数、是否保留
                             （select_on 为 test 的运行里，叫 valid 的字段都是测试集分数）
        transcripts/         每步的交互记录：Extractor 两轮答案、提示、每个错误的批改意见
        state.json           断点
        config.json、split.json、usage.json、summary.json
        eval_<split>_v<N>/   评测：metrics.json、predictions.json
```

## 六个数据集

| 名字 | 任务形式 | 训练池 | 测试 | 评分 |
|---|---|---|---|---|
| `gutbrainie` | 列出关系 | Train Gold 639 篇 | 官方 Dev 80 篇 | micro-F1 |
| `dimbre` | 列出关系 | train + dev 128 篇 | test 37 篇 | micro-F1 |
| `midred` | 列出关系 | train + dev 4531 句 | test 679 句 | micro-F1 |
| `midred_pairs` | 给实体对选标签（MiDRED 论文的口径） | train + dev 里有标注实体对的 1968 句、2433 对 | test 405 句、491 对 | 准确率；另报不含 no relation 的 micro-F1 |
| `biored` | 列出关系 | Train + Dev 500 篇 | Test 100 篇 | micro-F1 |
| `microbiorel` | 给实体对选标签 | 191 段 | 48 段（按段落重新切） | 准确率 |
| `recode` | 给实体对选标签 | train 352 句 | 官方 val 374 句 | 准确率 |

`main4` 和更早的运行：训练池再按文献切成更新集和验证集（默认 75% / 25%，`--seed 13`），测试集在训练中不碰。2026-12-06 起的运行：训练池全部当更新集，测试集决定每一步改写的去留（`--select-on test`，现在是新运行的默认）。

## 现在做到哪一步（2026-12-03）

- 六个数据集都能加载，实体位置和原文全部对得上。
- 六个数据集都用 mock 跑通了训练和评测的流程。
- 用真实模型（deepseek-v4.1-flash，推理强度 low）只在 MiDRED 上试过一次小规模训练（`results_new/deepseek-v4.1-flash_low/midred/check1`）：2 步、每步 8 句、验证只用 60 句。
  验证集 micro-F1 0.511 → 0.827；测试集前 150 句上 v0 是 0.468，v2 是 0.737，差值 +0.270，95% 区间 [0.168, 0.367]。
  这只说明链路是通的、规则能学进去；规模太小，不是这个数据集的正式结果。
- 正式训练 `main3` 于 2026-12-04 启动（`NAME=main3 bash scripts/run_all.sh`，六个数据集顺序跑，从 GutBrainIE 开始）；进度看 `results_new/deepseek-v4.1-flash_low/main3.log`。之前的 `main1`（旧 Reflector，啰嗦、只加不删，停在第 6 步）和 `main2`（改短后，每轮改动太大、连续被拒，停在第 4 步）只在 GutBrainIE 上跑过，过程见 `results_new/deepseek-v4.1-flash_low/gutbrainie/训练记录.md`。
- 结果（测试集，v0 → 训练后；模型都是 deepseek-v4.1-flash，推理强度 low，三个 agent 同一个模型）：老方法 `main3`：GutBrainIE 0.504 → 0.507（无提升）；DiMB-RE 0.609 → 0.680（成对差值 +0.071，95% 区间 [0.023, 0.128]）。新方法 `main4`：GutBrainIE 0.504 → 0.535（28 步留 2 步，成对差值 +0.031，区间 [−0.005, 0.071]；对 `main3` 最终版 +0.028，区间 [−0.002, 0.059]）。MiDRED 0.354 → 0.647（22 步留 7 步，成对差值 +0.293，区间 [0.248, 0.338]；测试集 679 句里 300 句没有标注关系，训练后仍在这些句子上多报 278 条，只看有关系的句子是 0.493 → 0.846）。MicrobioRel 准确率 0.622 → 0.691（10 步留 2 步，成对差值 +0.069，区间 [0.012, 0.130]）。RECoDe 准确率 0.704 → 0.729（10 步留 1 步，成对差值 +0.024，区间 [−0.048, 0.087]，不显著）。BioRED 0.362 → 0.474（19 步留 6 步，成对差值 +0.112，区间 [0.068, 0.159]；论文同口径下 GPT-4 是 0.468，微调的 PubMedBERT 是 0.586）。DiMB-RE 0.609 → 0.697（11 步留 2 步，成对差值 +0.088，区间 [0.039, 0.144]；对老方法 `main3` 最终版 +0.017，区间 [−0.047, 0.085]，分不出高下）。六个数据集的 `main4` 于 2026-12-05 全部跑完。完整表格见 `results_new/结果汇总.md`。
- 2026-12-04 用户决定其余数据集都用新方法重新训练：`NAME=main4 DATASETS="midred microbiorel recode biored dimbre" bash scripts/run_all.sh`，日志 `results_new/deepseek-v4.1-flash_low/main4.log`；`main3` 的 DiMB-RE 和 MiDRED（停在第 5 步）保留作对照。
- 2026-12-06 起改用新切分（不留验证集，测试集决定去留），运行名 `testsel1`，结果在 `results_new/claude-haiku-5-5_medium/`（模型 claude-haiku-5-5，推理强度 medium）。到 2026-12-06 晚：DiMB-RE、GutBrainIE、MicrobioRel、RECoDe 跑完，MiDRED 因接口周额度用完停在第 12 步，BioRED 没开始。这些测试分数参与了版本选择，不是留出的结果，不能直接和 `main4` 比。

## 和设计文档不一样或还没做的

- **提示由代码生成，不经过大模型。** Verifier 的提示（哪些错了、漏了几条、漏掉的关系的头实体是谁）由代码从比对结果直接写出，保证不泄漏答案。Verifier 的大模型调用只有一处：公布答案后给每个错误写批改意见。
- **instruction 超长时的压缩。** Reflector 的改写超过长度上限（或丢了关系类型）时，再调用一次让它压缩到上限的 90% 以内，最多两次；仍不合规才作废。
- **没有做的选项**：从另一个数据集带通用部分过来（`--init-from`）、用手写定义当起点（`--seed-instruction`）。
- **用哪些数据决定改写的去留，由 `select_on` 决定**（`--select-on`，新运行的默认值取 `.env` 的 `EVORE_SELECT_ON`）。2026-12-06 起是 `test`：训练池全部用于改写，测试集决定去留，这样得到的测试分数不是留出的结果。`main4` 和更早的运行是 `valid`（留出 25% 的训练池做验证集）。见 [EXPERIMENT.md](EXPERIMENT.md) 第四节。
- **Reflector 看到的错误有两种给法，由 `error_view` 决定**（`--error-view`，新运行的默认值取 `.env` 的 `EVORE_ERROR_VIEW`，2026-12-04 起是新方法 `proportional`；`main3` 及之前用的是老方法 `unfixed_first`）。新方法 `proportional`：每步最多展示 40 个错误，按多报、漏报、方向或类型错的实际比例抽；另给一张这一批的关系类型表（报了多少、对了多少、标准答案多少）。
  之前是"提示后仍错的排前面"，而提示会点名多报的条目，结果 GutBrainIE 上 74% 的错误是多报，Reflector 看到的却有 69% 是漏报。
- **Reflector 的约束**：每条规则一两句话、不引原文例子；每轮最多改 3 处（`max_changes_per_step`）；能看到当前版本和最近被拒改写在验证集上的 precision、recall。
- **一步的改动整体验证。** instruction 的改写和新案例合成一个候选，一起保留或一起丢掉。
- **分数是本框架自己的打分程序算的**，还没有和各数据集官方的评测脚本逐一核对。DiMB-RE 论文只算同句关系，这里跨句的也算。

## 要注意的

- **MiDRED 的官方切分里，训练和测试共用文献**：测试集 549 个 PMID 里有 484 个也在训练池，679 个测试句子里有 131 句的原文在训练池里出现过。
  memory 检索时不会取同一 PMID 的案例，所以案例不会直接泄漏；但这是数据集本身的性质，报告结果时要说明。其余五个数据集的训练池和测试集没有共用的文献。
- **MicrobioRel-cur 按段落重新切过**，和论文的切分不同，数字不能直接和论文比。
- **GutBrainIE 和 RECoDe 的官方测试集答案不公开**，这里用官方的开发集当测试集。
- **推理 token 计入输出上限。** GutBrainIE 一篇摘要在推理强度 low 下平均要 1 万多输出 token，长的到 1.7 万；上限设成 16000 时大量调用被截断、
  被当成空答案（作废的 `results_new/deepseek-v4.1-flash_low/gutbrainie/main1_void_truncated`）。现在上限是 40000；仍被截断的文本用不推理的设置（`.env` 里的
  `GB_LLM_EXTRA_BODY_EXTRACTOR_FAST`）重答一次，验证结果里会写明失败和重答的次数。推理强度不能降到 none：GutBrainIE 16 篇验证文献上 v0 是 0.289，low 是 0.564。
- 模型回复有缓存（`.cache/llm/`），同样的提示词不会重复调用；要重新调用加 `--no-cache`。
