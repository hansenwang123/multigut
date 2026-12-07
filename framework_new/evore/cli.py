"""Command line.

    python3 -m evore datasets
    python3 -m evore train --dataset midred --name run1
    python3 -m evore eval  --dataset midred --name run1 --split test
    python3 -m evore show  --dataset midred --name run1

Results go to ../results_new/<model>/<dataset>/<name>/, so that runs of different models never share a folder.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import llm as llm_module
from .agents import mock_handler
from .config import Config
import time

from .data import LOADERS, SPLIT_NOTES, load_dataset
from .evaluate import score
from .instruction import InstructionStore, initial_instruction
from .memory import CaseMemory
from .train import Runner, Trainer, split_pool

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT.parent / "results_new"


def model_tag(args) -> str:
    """The folder of the model in use: its name plus the reasoning effort, e.g. deepseek-v4.1-flash_low.
    Results of different models, or of one model at different reasoning efforts, are not comparable."""
    if args.llm == "mock":
        return "mock"
    llm_module.load_env_file(ROOT / ".env")
    if args.llm == "claude-cli":      # Claude through the local Claude Code command line
        tag = ((getattr(args, "model", None) or os.getenv("EVORE_CLAUDE_MODEL", "") or "claude-opus-5-5")
               + "_" + (os.getenv("EVORE_CLAUDE_EFFORT", "") or "medium"))
        return "".join(c if c.isalnum() or c in "._-" else "-" for c in tag)
    if args.llm == "claude-desktop":  # Claude of the desktop app, through the request queue
        tag = ((getattr(args, "model", None) or os.getenv("EVORE_DESKTOP_MODEL", "") or "claude-opus-5-5")
               + "_" + (os.getenv("EVORE_DESKTOP_EFFORT", "") or "high"))
        return "".join(c if c.isalnum() or c in "._-" else "-" for c in tag)
    model = getattr(args, "model", None) or os.getenv("GB_LLM_MODEL", "") or "unknown-model"
    effort = json.loads(os.getenv("GB_LLM_EXTRA_BODY", "") or "{}").get("reasoning_effort")
    tag = model + (f"_{effort}" if effort else "")
    return "".join(c if c.isalnum() or c in "._-" else "-" for c in tag)


def results_root(args) -> Path:
    """results_new, or the folder given with --results-root (e.g. results_new/test for trial runs)."""
    root = getattr(args, "results_root", None)
    return Path(root).resolve() if root else RESULTS


def run_dir(args) -> Path:
    return results_root(args) / model_tag(args) / args.dataset / args.name


def record(args, title: str, lines: list[str]):
    """Append an entry to the dataset's training record, results_new/<model>/<dataset>/训练记录.md."""
    dataset = args.dataset
    path = results_root(args) / model_tag(args) / dataset / "训练记录.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        path.write_text(f"# {dataset} 训练记录\n\n每次训练和评测由程序自动追加一条。\n\n数据切分：{SPLIT_NOTES.get(dataset, '')}\n",
                        encoding="utf-8")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(f"\n## {time.strftime('%Y-%m-%d %H:%M')} {title}\n" + "\n".join(f"- {line}" for line in lines) + "\n")


def command_line() -> str:
    return "python3 -m evore " + " ".join(sys.argv[1:])


def make_llm(args, folder: Path):
    trace = llm_module.Trace(folder / "trace.jsonl") if getattr(args, "trace", False) else None
    if args.llm == "mock":
        return llm_module.MockLLM(handler=mock_handler, trace=trace)
    llm_module.load_env_file(ROOT / ".env")
    cache = None if args.no_cache else ROOT / ".cache" / "llm"
    if args.llm == "claude-desktop":
        return llm_module.DesktopQueueLLM(model=args.model or None, queue_dir=ROOT / ".cache" / "desktop_queue",
                                          trace=trace, cache_dir=cache)
    if args.llm == "claude-cli":
        return llm_module.ClaudeCodeLLM(model=args.model or None, trace=trace, cache_dir=cache)
    return llm_module.ChatLLM(model=args.model or None, trace=trace,
                              cache_dir=None if args.no_cache else ROOT / ".cache" / "llm")


def make_config(args, folder: Path) -> Config:
    """Settings of an existing run are reused; options given on the command line override them."""
    cfg = Config(dataset=args.dataset)
    saved = folder / "config.json"
    llm_module.load_env_file(ROOT / ".env")
    if not saved.is_file() and os.getenv("EVORE_ERROR_VIEW"):      # the method new runs start with; see .env
        cfg.error_view = os.environ["EVORE_ERROR_VIEW"]
    if not saved.is_file() and os.getenv("EVORE_SELECT_ON"):       # which texts decide in new runs; see .env
        cfg.select_on = os.environ["EVORE_SELECT_ON"]
    if saved.is_file():
        for key, value in json.loads(saved.read_text(encoding="utf-8")).items():
            if hasattr(cfg, key):
                setattr(cfg, key, value)
    for key in vars(cfg):
        value = getattr(args, key, None)
        if value is not None:
            setattr(cfg, key, value)
    if getattr(args, "no_memory", False):
        cfg.use_memory = False
    if getattr(args, "no_review", False):
        cfg.review = False
    return cfg


def cmd_datasets(args) -> int:
    for name in LOADERS:
        spec, splits = load_dataset(name)
        parts = []
        for split, items in splits.items():
            size = (f"{sum(len(i.relations) for i in items)} relations" if spec.task == "extract"
                    else f"{sum(len(i.pairs) for i in items)} pairs")
            parts.append(f"{split}: {len(items)} {spec.unit}s, {size}")
        print(f"{name:12s} {spec.task:9s} {len(spec.entity_types):2d} entity types, {len(spec.relations):2d} relation types | "
              + " | ".join(parts))
    return 0


def cmd_train(args) -> int:
    folder = run_dir(args)
    cfg = make_config(args, folder)
    spec, splits = load_dataset(args.dataset)
    client = make_llm(args, folder)
    trainer = Trainer(cfg, spec, client, folder, splits["pool"], test=splits["test"])
    stopped = ""
    try:
        summary = trainer.run()
    except llm_module.StopRun as error:
        trainer._save()
        stopped = str(error)[:300]
    started = getattr(trainer, "started", None)
    usage = client.usage.snapshot()
    base = trainer.state["base"] or {}
    record(args, f"训练 {args.name}", [
        f"命令：`{command_line()}`",
        f"模型：{client.name_for('extractor')}",
        (f"数据：更新集 {len(trainer.update)} 条（训练池全部，没有留验证集），用测试集 {len(trainer.valid)} 条决定去留"
         f"（select_on test；下面写的“验证集”分数都是测试集分数，它参与了版本选择，不是留出的结果）"
         if cfg.select_on == "test" else
         f"数据：更新集 {len(trainer.update)} 条，验证集 {len(trainer.valid)} 条"
         f"（valid_fraction {cfg.valid_fraction}，seed {cfg.seed}" + (f"，只用前 {cfg.valid_limit} 条验证" if cfg.valid_limit else "") + "）"),
        f"设置：每步 {cfg.batch_size} 条，最多 {cfg.epochs} 遍，提示后重答 {cfg.hint_rounds} 轮，"
        f"Verifier 批改意见{'开' if cfg.review else '关'}，每条文本检索 {cfg.k_cases if cfg.use_memory else 0} 条案例，"
        f"保留门槛 {cfg.min_delta}，连续 {cfg.patience} 步无保留则停，instruction 上限 {cfg.max_instruction_chars} 字符",
        (f"过程：第 {started['step'] + 1}–{trainer.state['step']} 步；instruction v{started['version']} → "
         f"v{trainer.store.current['version']}；memory {started['cases']} → {len(trainer.memory.cases)} 条；"
         f"验证集 {started['valid']} → {base.get('score')}（{base.get('metric', '')}）；"
         f"被拒的改写累计 {len(trainer.store.rejected)} 次") if started else "过程：没有开始（验证集基线没有跑完）",
        f"结束原因：{('中断：' + stopped) if stopped else (trainer.state['done'] or '达到本次运行的步数上限（可续跑）')}",
        f"调用：{usage.get('calls', 0)} 次（另有 {usage.get('cache_hits', 0)} 次取自缓存），"
        f"输入 {usage.get('prompt_tokens', 0)} token，输出 {usage.get('completion_tokens', 0)} token",
        f"文件：`results_new/{model_tag(args)}/{args.dataset}/{args.name}/`（log.jsonl 每步一行，transcripts/ 每步的交互记录，instructions/ 各版本）",
    ])
    if stopped:
        print(f"stopped: {stopped}\nThe run is saved; the same command continues it.", file=sys.stderr)
        return 2
    print(json.dumps({k: v for k, v in summary.items() if k != "validation"}, indent=2, ensure_ascii=False))
    print("validation:", summary["validation"]["summary"])
    print("results in", folder)
    return 0


def cmd_eval(args) -> int:
    folder = run_dir(args)
    cfg = make_config(args, folder)
    spec, splits = load_dataset(args.dataset)
    store = InstructionStore.load(folder / "instruction.json")
    if store.versions:
        version = store.current["version"] if args.version is None else args.version
        instruction = store.text(version)
        memory = CaseMemory.load(folder / "memory.json")
    else:                                   # no training under this name: the starting point
        version, instruction, memory = 0, initial_instruction(spec), CaseMemory()
    if args.version is not None and store.versions and args.version != store.current["version"]:
        # the memory grew together with the instruction: keep only the cases that existed at that version
        last_step = next(v["step"] for v in store.versions if v["version"] == args.version)
        later = [v["step"] for v in store.versions if v["version"] > args.version]
        limit = (min(later) - 1) if later else last_step
        memory.cases = [case for case in memory.cases if case.step <= limit]
        memory._index = None
    items = splits["test"] if args.split == "test" else split_pool(cfg, spec, splits["pool"], splits["test"])[1]
    if args.limit:
        items = items[:args.limit]
    client = make_llm(args, folder)
    runner = Runner(cfg, spec, client)
    try:
        answers, failed = runner.predict(items, instruction, memory if cfg.use_memory else None)
    except llm_module.StopRun as error:
        print(f"stopped: {error}", file=sys.stderr)
        return 2
    result = score(spec, items, answers, ci=True)
    result.update({"dataset": args.dataset, "run": args.name, "split": args.split, "instruction_version": version,
                   "memory_cases": len(memory.cases) if cfg.use_memory else 0, "failed_calls": len(failed),
                   "fallback_calls": sum(1 for answer in answers.values() if answer.fallback),
                   "model": client.name, "usage": client.usage.snapshot()})
    tag = f"eval_{args.split}_v{version}" + ("" if cfg.use_memory else "_nomemory") + (f"_first{args.limit}" if args.limit else "")
    out = folder / tag
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "predictions.json").write_text(json.dumps(
        {item.item_id: {"relations": answers[item.item_id].relations, "labels": answers[item.item_id].labels}
         for item in items}, ensure_ascii=False, indent=1), encoding="utf-8")
    record(args, f"评测 {args.name}（{args.split}）", [
        f"命令：`{command_line()}`", f"模型：{client.name_for('extractor')}",
        f"{len(items)} 条，instruction v{version}，memory {result['memory_cases']} 条：{result['summary']}；"
        f"95% 区间 {result['ci95']}" + (f"；{len(failed)} 次调用失败" if failed else ""),
        f"文件：`results_new/{model_tag(args)}/{args.dataset}/{args.name}/{tag}/`"])
    print(f"{args.dataset} {args.split} ({len(items)} items), instruction v{version}, "
          f"{result['memory_cases']} memory cases: {result['summary']}; 95% interval {result['ci95']}"
          + (f"; {len(failed)} calls failed" if failed else ""))
    print("written to", out)
    return 0


def cmd_show(args) -> int:
    folder = run_dir(args)
    store = InstructionStore.load(folder / "instruction.json")
    if not store.versions:
        print("no run at", folder)
        return 1
    if args.text:
        print(store.text(args.version))
        return 0
    for version in store.versions:
        valid = version.get("valid") or {}
        print(f"v{version['version']} (step {version['step']}): validation {valid.get('score')}")
        for change in version.get("changes", []):
            print(f"    - {change.get('change', '')}")
    print(f"{len(store.rejected)} rewrites were tried and dropped; "
          f"{len(CaseMemory.load(folder / 'memory.json').cases)} memory cases")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="evore", description="Self-evolving prompt and memory for relation extraction")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("datasets", help="list the datasets and their sizes").set_defaults(func=cmd_datasets)

    def common(p):
        p.add_argument("--dataset", required=True, choices=list(LOADERS))
        p.add_argument("--name", required=True, help="run name; results go to results_new/<model>/<dataset>/<name>/")
        p.add_argument("--llm", choices=["chat", "claude-cli", "claude-desktop", "mock"], default="chat",
                       help="chat: the gateway of .env; claude-cli: Claude through the local Claude Code command "
                            "line, without tools; claude-desktop: Claude of the desktop app, each prompt answered "
                            "by a subagent of the open session (see DesktopQueueLLM); mock: offline test, no model")
        p.add_argument("--model", default="", help="override GB_LLM_MODEL")
        p.add_argument("--no-cache", action="store_true", help="do not reuse stored replies")
        p.add_argument("--trace", action="store_true", help="write every prompt and reply to trace.jsonl")
        p.add_argument("--workers", type=int)
        p.add_argument("--k-cases", dest="k_cases", type=int, help="memory cases shown per text")
        p.add_argument("--no-memory", action="store_true", help="do not show memory cases")
        p.add_argument("--seed", type=int)
        p.add_argument("--valid-fraction", dest="valid_fraction", type=float)
        p.add_argument("--valid-limit", dest="valid_limit", type=int)
        p.add_argument("--results-root", dest="results_root", default="",
                       help="folder to write to instead of results_new (the model and dataset folders go below it)")

    train = sub.add_parser("train", help="evolve the instruction and the memory on a dataset")
    common(train)
    train.add_argument("--batch-size", dest="batch_size", type=int)
    train.add_argument("--epochs", type=int)
    train.add_argument("--max-steps", dest="max_steps", type=int, help="steps in this run; the run can be continued")
    train.add_argument("--hint-rounds", dest="hint_rounds", type=int, choices=[0, 1])
    train.add_argument("--no-review", action="store_true", help="skip the Verifier's comments")
    train.add_argument("--min-delta", dest="min_delta", type=float)
    train.add_argument("--patience", type=int)
    train.add_argument("--error-view", dest="error_view", choices=["unfixed_first", "proportional"],
                       help="which errors the Reflector is shown (default for a new run: EVORE_ERROR_VIEW in .env)")
    train.add_argument("--max-instruction-chars", dest="max_instruction_chars", type=int)
    train.add_argument("--keep-empty", dest="keep_empty", action="store_true", default=None)
    train.add_argument("--max-changes", dest="max_changes_per_step", type=int,
                       help="statements the Reflector may change per step (default 3)")
    train.add_argument("--max-cases", dest="max_cases_per_step", type=int,
                       help="memory cases the Reflector may store per step (default 6)")
    train.add_argument("--accept-rule", dest="accept_rule", choices=["delta", "paired"],
                       help="delta: score above the current one by more than --min-delta; paired: also higher on "
                            "at least --accept-share of the resampled validation sets")
    train.add_argument("--accept-share", dest="accept_share", type=float)
    train.add_argument("--rebase", action="store_true", default=None,
                       help="after keeping a version, answer the validation texts again and beat that score")
    train.add_argument("--split-accept", dest="split_accept", action="store_true", default=None,
                       help="judge the rewritten instruction and the new memory cases apart")
    train.add_argument("--seed-definitions", dest="seed_definitions",
                       help="JSON file with label definitions to put into version 0")
    train.add_argument("--relation-feedback", dest="relation_feedback", action="store_true", default=None,
                       help="show the Reflector per-relation results of the current and the rejected versions")
    train.add_argument("--select-on", dest="select_on", choices=["valid", "test"],
                       help="valid: hold out part of the pool to decide what is kept (default); test: use the "
                            "whole pool for the updates and let the test texts decide (the test score is then "
                            "not a held-out result)")
    train.set_defaults(func=cmd_train)

    evaluate = sub.add_parser("eval", help="score a run (or the starting instruction) on test or validation texts")
    common(evaluate)
    evaluate.add_argument("--split", choices=["test", "valid"], default="test")
    evaluate.add_argument("--version", type=int, help="instruction version (default: the latest)")
    evaluate.add_argument("--limit", type=int, help="only the first N items")
    evaluate.set_defaults(func=cmd_eval)

    show = sub.add_parser("show", help="list the instruction versions of a run")
    show.add_argument("--dataset", required=True, choices=list(LOADERS))
    show.add_argument("--name", required=True)
    show.add_argument("--text", action="store_true", help="print the instruction itself")
    show.add_argument("--version", type=int)
    show.add_argument("--results-root", dest="results_root", default="")
    show.set_defaults(func=cmd_show, llm="chat", model="")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
