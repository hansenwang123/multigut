"""Prediction and the training loop.

One training step, on a batch of update texts:
  1. The Extractor answers with the current instruction and memory. Only this first answer counts as the score.
  2. The Verifier grades it against the reference (code), gives a hint without the answers, and the
     Extractor answers again.
  3. The Verifier comments on every error.
  4. The Reflector reads the exchange, rewrites the instruction and picks cases for the memory.
  5. The rewritten instruction and the enlarged memory are tried on the held-out validation texts and kept
     only if the score rises by more than min_delta; otherwise both are dropped and the rewrite is put on record.
Training stops after `epochs` passes over the update texts, or after `patience` steps in a row with nothing kept.
Everything is saved after every step, so a stopped run continues where it was.
"""
from __future__ import annotations

import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .agents import Answer, Extractor, Reflector, Transcript, Verifier
from .config import Config
from .data import Item, Spec, split_by_group
from .evaluate import paired_difference, score
from .instruction import InstructionStore, check_instruction, initial_instruction, load_definitions
from .llm import BaseLLM, LLMError, StopRun
from .memory import CaseMemory


class Runner:
    """The agents and how a set of texts is answered."""

    def __init__(self, cfg: Config, spec: Spec, llm: BaseLLM):
        self.cfg, self.spec, self.llm = cfg, spec, llm
        self.extractor = Extractor(llm, spec, cfg)
        self.verifier = Verifier(llm, spec, cfg)
        self.reflector = Reflector(llm, spec, cfg, self.verifier)

    def _map(self, work, things: list) -> list:
        if self.cfg.workers <= 1 or len(things) <= 1:
            return [work(thing) for thing in things]
        with ThreadPoolExecutor(max_workers=self.cfg.workers) as pool:
            return list(pool.map(work, things))

    def cases_for(self, item: Item, memory: CaseMemory | None):
        if memory is None or not self.cfg.use_memory:
            return []
        return memory.retrieve(item, self.cfg.k_cases)

    def predict(self, items: list[Item], instruction: str, memory: CaseMemory | None) -> tuple[dict, list[str]]:
        """({item id: Answer}, ids of the items whose call failed). A failed item gets an empty answer."""
        failed: list[str] = []

        def work(item: Item):
            try:
                return self.extractor.answer(item, instruction, self.cases_for(item, memory))
            except StopRun:
                raise
            except LLMError:
                failed.append(item.item_id)
                return Answer()

        answers = self._map(work, items)
        return {item.item_id: answer for item, answer in zip(items, answers)}, failed


def split_pool(cfg: Config, spec: Spec, pool: list[Item], test: list[Item] | None = None) -> tuple[list[Item], list[Item]]:
    """(update texts, texts that decide what is kept). Texts of one document stay on one side. Extraction texts
    without any annotated relation are left out of the update texts: many of them were simply not annotated,
    and every answer on them would be counted as a mistake.
    With select_on "test" the whole pool is used for the updates and the test texts decide."""
    if cfg.select_on == "test":
        if not test:
            raise ValueError("select_on test needs the test texts")
        update, valid = list(pool), list(test)
    else:
        update, valid = split_by_group(pool, cfg.valid_fraction, cfg.seed)
    if spec.task == "extract" and not cfg.keep_empty:
        update = [item for item in update if item.relations]
    if cfg.valid_limit:
        valid = valid[:cfg.valid_limit]
    return update, valid


class Trainer(Runner):
    def __init__(self, cfg: Config, spec: Spec, llm: BaseLLM, run_dir: Path, pool: list[Item], log=print,
                 test: list[Item] | None = None):
        super().__init__(cfg, spec, llm)
        self.run_dir, self.log = Path(run_dir), log
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.update, self.valid = split_pool(cfg, spec, pool, test)
        # what the deciding texts are called in the log; the fields of the saved files keep the name "valid"
        self.judged = "test" if cfg.select_on == "test" else "validation"
        self.by_id = {item.item_id: item for item in self.update}
        self.store = InstructionStore.load(self.run_dir / "instruction.json")
        if not self.store.versions:
            definitions = load_definitions(cfg.seed_definitions)
            self.store.start(initial_instruction(spec, definitions),
                             note="generated from the dataset spec"
                                  + (f" with the definitions of {cfg.seed_definitions}" if definitions else ""))
            self.store.save()
        self.base_answers = None     # the answers behind state["base"], for paired comparisons (not saved: cached)
        self.memory = CaseMemory.load(self.run_dir / "memory.json")
        self.state = {"step": 0, "epoch": 0, "order": [], "cursor": 0, "since_kept": 0, "base": None, "done": ""}
        if (self.run_dir / "state.json").is_file():
            self.state.update(json.loads((self.run_dir / "state.json").read_text(encoding="utf-8")))
        (self.run_dir / "config.json").write_text(json.dumps(cfg.to_dict(), indent=2), encoding="utf-8")
        (self.run_dir / "split.json").write_text(json.dumps(
            {"select_on": cfg.select_on, "update": [item.item_id for item in self.update],
             "valid": [item.item_id for item in self.valid]}),
            encoding="utf-8")

    def _rule_text(self) -> str:
        cfg = self.cfg
        if cfg.accept_rule == "paired":
            return f"rule paired: gain > {cfg.min_delta} and higher on >= {cfg.accept_share:.0%} of resamples"
        return f"rule delta, threshold {cfg.min_delta}"

    # -- bookkeeping -------------------------------------------------------
    def _save(self):
        self.store.save()
        self.memory.save(self.run_dir / "memory.json")
        (self.run_dir / "state.json").write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        (self.run_dir / "usage.json").write_text(json.dumps(self.llm.usage.snapshot(), indent=2), encoding="utf-8")

    def _log_row(self, row: dict):
        with open(self.run_dir / "log.jsonl", "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def _valid_answers(self, instruction: str, memory: CaseMemory) -> tuple[dict, dict]:
        """(score on the validation texts, the answers behind it)."""
        answers, failed = self.predict(self.valid, instruction, memory)
        result = score(self.spec, self.valid, answers)
        result["failed_calls"] = len(failed)
        result["fallback_calls"] = sum(1 for answer in answers.values() if answer.fallback)
        if result["failed_calls"] or result["fallback_calls"]:
            result["summary"] += (f"; {result['failed_calls']} calls failed, "
                                  f"{result['fallback_calls']} answered by the fast setting")
        # kept small: right / reported / in the reference per relation type (read by relation_feedback)
        result["per_relation"] = {label: {k: row[k] for k in ("tp", "predicted", "gold")}
                                  for label, row in result.get("per_relation", {}).items()}
        return result, answers

    def _valid(self, instruction: str, memory: CaseMemory) -> dict:
        return self._valid_answers(instruction, memory)[0]

    def _base(self) -> tuple[dict, dict]:
        """The score to beat and its answers. After a restart the answers come back from the cache."""
        if self.state["base"] is None or self.base_answers is None:
            previous = getattr(self.llm, "salt", "")
            self.llm.salt = self.state.get("base_salt", "")
            try:
                result, answers = self._valid_answers(self.store.text(), self.memory)
            finally:
                self.llm.salt = previous
            if self.state["base"] is None:
                self.state["base"] = result
            self.base_answers = answers
        return self.state["base"], self.base_answers

    def _judge(self, base: dict, base_answers: dict, trial: dict, answers: dict) -> dict:
        """Whether a candidate scored on the validation texts beats the current version."""
        verdict = {"delta": round(trial["score"] - base["score"], 4)}
        passed = trial["score"] > base["score"] + self.cfg.min_delta
        if self.cfg.accept_rule == "paired":
            paired = paired_difference(self.spec, self.valid, answers, base_answers)
            verdict["share_above"] = paired["share_above"]
            passed = passed and paired["share_above"] >= self.cfg.accept_share
        verdict["pass"] = passed
        return verdict

    def _rebase(self, step: int) -> dict:
        """A fresh answer of the validation texts with the version just kept, used as the score to beat."""
        salt = f"rebase-step{step}"
        previous = getattr(self.llm, "salt", "")
        self.llm.salt = salt
        try:
            result, answers = self._valid_answers(self.store.text(), self.memory)
        finally:
            self.llm.salt = previous
        self.state["base"], self.state["base_salt"], self.base_answers = result, salt, answers
        return result

    # -- one training text -------------------------------------------------
    def _exchange(self, item: Item) -> Transcript | None:
        instruction = self.store.text()
        try:
            cases = self.cases_for(item, self.memory)
            first = self.extractor.answer(item, instruction, cases)
            transcript = Transcript(item, first, self.verifier.grade(item, first))
            if transcript.errors and self.cfg.hint_rounds > 0:
                transcript.hint = self.verifier.hint(item, first, transcript.errors)
                transcript.second = self.extractor.answer(item, instruction, cases, previous=first,
                                                          feedback=transcript.hint)
                transcript.new_errors = self.verifier.settle(item, transcript.errors, transcript.second)
            return transcript
        except StopRun:
            raise
        except LLMError:
            return None

    def _review(self, transcript: Transcript):
        try:
            self.verifier.review(transcript)
        except StopRun:
            raise
        except LLMError:
            pass                    # the errors go to the Reflector without comments

    # -- one step ----------------------------------------------------------
    def step(self, batch: list[Item]) -> dict:
        cfg, step = self.cfg, self.state["step"] + 1
        version = self.store.current["version"]
        transcripts = [t for t in self._map(self._exchange, batch) if t is not None]
        number = 0
        for transcript in transcripts:
            for error in transcript.errors:
                number += 1
                error.xid, error.item_id = f"X{number}", transcript.item.item_id
        if cfg.review:
            self._map(self._review, [t for t in transcripts if t.errors])
        graded = [t.item for t in transcripts]
        first = score(self.spec, graded, {t.item.item_id: t.first for t in transcripts})
        second = score(self.spec, graded, {t.item.item_id: t.second or t.first for t in transcripts})
        target = self.run_dir / "transcripts" / f"step_{step:04d}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps([t.to_dict() for t in transcripts], ensure_ascii=False, indent=1), encoding="utf-8")
        row = {"step": step, "epoch": self.state["epoch"] + 1, "items": [item.item_id for item in batch],
               "failed_items": len(batch) - len(transcripts), "instruction_version": version,
               "memory_cases": len(self.memory.cases), "batch_score": first["score"],
               "batch_score_after_hint": second["score"], "errors": number,
               "fixed_after_hint": sum(1 for t in transcripts for e in t.errors if e.status == "fixed"),
               "kept": False, "decision": ""}
        if number == 0:
            row["decision"] = "no errors in this batch; nothing to learn from"
            return row

        proposal = self.reflector.propose(
            self.store.text(), transcripts, first, self.store.rejected, base=self.state["base"],
            valid_of={row["version"]: row.get("valid") for row in self.store.versions})
        problem = check_instruction(proposal["instruction"], self.spec, cfg.max_instruction_chars)
        changed = not problem and proposal["instruction"] != self.store.text()
        candidate_text = proposal["instruction"] if changed else self.store.text()
        candidate_memory = self.memory.clone()
        for transcript, error, lesson in proposal["cases"]:
            candidate_memory.add(self.reflector.make_case(transcript, error, lesson, step))
        added = len(candidate_memory.cases) - len(self.memory.cases)
        row.update({"analysis": proposal["analysis"], "changes": proposal["changes"],
                    "instruction_changed": changed, "instruction_problem": problem, "cases_proposed": added,
                    "instruction_repairs": proposal.get("repairs", 0), "instruction_chars": len(candidate_text),
                    "changes_listed": len(proposal["changes"])})
        if not changed and not added:
            row["decision"] = "the Reflector proposed nothing usable" + (f" ({problem})" if problem else "")
            return row

        base, base_answers = self._base()
        # What is tried: the whole candidate, or (split_accept) the new instruction and the new cases apart.
        if cfg.split_accept and changed and added:
            options = {"instruction": (candidate_text, self.memory), "memory": (self.store.text(), candidate_memory)}
        else:
            options = {"both": (candidate_text, candidate_memory)}
        tried = {}
        for label, (text, mem) in options.items():
            result, answers = self._valid_answers(text, mem)
            tried[label] = (text, mem, result, answers, self._judge(base, base_answers, result, answers))
        winners = [label for label, entry in tried.items() if entry[4]["pass"]]
        if cfg.split_accept and len(winners) == 2:           # both helped alone: try them together
            result, answers = self._valid_answers(candidate_text, candidate_memory)
            tried["both"] = (candidate_text, candidate_memory, result, answers,
                             self._judge(base, base_answers, result, answers))
            best = max(winners, key=lambda label: tried[label][2]["score"])
            together_ok = tried["both"][4]["pass"] and result["score"] >= tried[best][2]["score"]
            chosen = "both" if together_ok else best
        else:
            chosen = winners[0] if winners else None
        main = tried[chosen] if chosen else tried.get("both") or tried["instruction"]
        trial = main[2]
        row.update({"valid_before": base["score"], "valid_after": trial["score"],
                    "valid_failed_calls": trial["failed_calls"], "valid_fallback_calls": trial["fallback_calls"],
                    "tried": {label: {"score": entry[2]["score"], **entry[4]} for label, entry in tried.items()},
                    "chosen": chosen or ""})
        instruction_kept = chosen is not None and tried[chosen][0] != self.store.text()
        if changed and not instruction_kept:                 # the rewrite goes on record as rejected
            entry = tried.get("instruction") or tried["both"]
            why = (f"{self.judged} {base['score']:.4f} -> {entry[2]['score']:.4f}, not kept"
                   + f" ({self._rule_text()})")
            self.store.reject(candidate_text, step, proposal["analysis"], proposal["changes"], entry[2], why,
                              base=base)
        if chosen is not None:
            text, mem, result, answers, _ = tried[chosen]
            if instruction_kept:
                self.store.accept(text, step, proposal["analysis"], proposal["changes"], result)
            self.memory = mem
            self.state["base"], self.state["base_salt"], self.base_answers = result, "", answers
            row.update({"kept": True, "instruction_version": self.store.current["version"],
                        "memory_cases": len(self.memory.cases),
                        "decision": f"kept ({chosen}): {self.judged} {base['score']:.4f} -> {result['score']:.4f}"})
            if cfg.rebase:
                again = self._rebase(step)
                row["rebase_score"] = again["score"]
                row["decision"] += f"; answered again: {again['score']:.4f} (the score to beat from now on)"
        else:
            row["decision"] = (f"dropped: {self.judged} {base['score']:.4f} -> {trial['score']:.4f}, "
                               f"not kept ({self._rule_text()})")
        if trial["failed_calls"] or trial["fallback_calls"]:
            row["decision"] += (f" ({trial['failed_calls']} {self.judged} calls failed, "
                                f"{trial['fallback_calls']} answered by the fast setting)")
        return row

    # -- the loop ------------------------------------------------------------
    def run(self) -> dict:
        cfg, state = self.cfg, self.state
        self.log(f"{self.spec.name}: {len(self.update)} update texts, {len(self.valid)} {self.judged} texts; "
                 f"instruction v{self.store.current['version']}, {len(self.memory.cases)} memory cases")
        if state["base"] is None:
            self._base()
            if self.store.current["valid"] is None:
                self.store.current["valid"] = state["base"]
            self._save()
        self.log(f"{self.judged} before this run: {state['base']['summary']}")
        self.started = {"step": state["step"], "version": self.store.current["version"],
                        "cases": len(self.memory.cases), "valid": state["base"]["score"]}
        steps_here = 0
        state["done"] = ""
        while not state["done"]:
            if state["epoch"] >= cfg.epochs:
                state["done"] = f"finished {cfg.epochs} passes over the update texts"
                break
            if state["since_kept"] >= cfg.patience:          # also when a finished run is started again
                state["done"] = f"{cfg.patience} steps in a row without anything kept"
                break
            if not state["order"]:
                order = [item.item_id for item in self.update]
                random.Random(cfg.seed + state["epoch"]).shuffle(order)
                state["order"], state["cursor"] = order, 0
            if cfg.max_steps is not None and steps_here >= cfg.max_steps:
                break
            batch = [self.by_id[i] for i in state["order"][state["cursor"]:state["cursor"] + cfg.batch_size]
                     if i in self.by_id]
            started = time.time()
            row = self.step(batch)
            row["seconds"] = round(time.time() - started, 1)
            state["step"] += 1
            state["cursor"] += cfg.batch_size
            state["since_kept"] = 0 if row["kept"] else state["since_kept"] + 1
            steps_here += 1
            self._log_row(row)
            self.log(f"step {row['step']}: batch {row['batch_score']:.3f} (after hint {row['batch_score_after_hint']:.3f}), "
                     f"{row['errors']} errors, {row['fixed_after_hint']} fixed after hint | {row['decision']} | "
                     f"instruction v{row['instruction_version']}, {row['memory_cases']} cases, {row['seconds']}s")
            if state["cursor"] >= len(state["order"]):
                state["epoch"] += 1
                state["order"], state["cursor"] = [], 0
            if state["since_kept"] >= cfg.patience:
                state["done"] = f"{cfg.patience} steps in a row without anything kept"
            self._save()
        self._save()
        summary = {"dataset": self.spec.name, "steps": state["step"], "stopped": state["done"] or "paused (max steps of this run)",
                   "instruction_version": self.store.current["version"], "memory_cases": len(self.memory.cases),
                   "validation": state["base"],
                   "versions": [{"version": v["version"], "step": v["step"],
                                 "valid": (v["valid"] or {}).get("score")} for v in self.store.versions],
                   "rejected_rewrites": len(self.store.rejected)}
        (self.run_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        return summary
