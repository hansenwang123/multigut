"""Run settings."""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class Config:
    dataset: str = "gutbrainie"
    seed: int = 13

    # Extractor
    k_cases: int = 4                    # memory cases shown per text (0: memory off)
    use_memory: bool = True

    # Training
    valid_fraction: float = 0.25        # share of the pool's documents held out to decide what is kept
    valid_limit: int | None = None      # validate on the first N held-out items only (cheaper, noisier)
    batch_size: int = 8                 # training texts per step
    epochs: int = 2                     # passes over the update texts
    max_steps: int | None = None        # stop after this many steps in this run (training can be resumed)
    hint_rounds: int = 1                # times the Extractor may answer again after a hint (0: no retry)
    review: bool = True                 # the Verifier comments on every error (one call per text with errors)
    min_delta: float = 0.003            # a rewrite is kept only if the validation score rises by more than this
    patience: int = 6                   # stop after this many steps in a row without an accepted rewrite
    max_instruction_chars: int = 12000
    max_errors_shown: int = 40          # errors of a batch shown to the Reflector
    max_cases_per_step: int = 6         # cases the Reflector may store per step
    max_changes_per_step: int = 3       # statements the Reflector may add, reword, merge or delete per step
    # Which errors the Reflector is shown. "unfixed_first": those still wrong after the hint first (the method
    # until 2026-12-04; a run saved without this field used it). "proportional": a sample in proportion to the
    # kinds of error, plus a table of the relation types in the batch.
    error_view: str = "unfixed_first"
    keep_empty: bool = False            # extraction: also train on texts without any annotated relation

    # Options added 2026-12-05 for the GutBrainIE comparisons; the defaults keep the behaviour of main4.
    # How a candidate is judged on the validation texts. "delta": its score must exceed the current one by more
    # than min_delta. "paired": also, in at least `accept_share` of the resamples of the validation texts (both
    # versions scored on the same resampled texts) the candidate must score higher.
    accept_rule: str = "delta"
    accept_share: float = 0.9
    # After a candidate is kept, answer the validation texts once more with it (a fresh sample) and use that as
    # the score to beat, instead of the score that won the comparison (which is biased upwards by the choice).
    rebase: bool = False
    # Judge the rewritten instruction and the new memory cases apart (each against the current version, then
    # together), so that one cannot sink the other.
    split_accept: bool = False
    # A JSON file with definitions to put into version 0: {"relations": {label: text}, "entity_types": {...}}.
    seed_definitions: str = ""
    # Show the Reflector, per relation type, what the current version and the rejected revisions got right and
    # reported on the validation texts.
    relation_feedback: bool = False
    # Which texts decide whether a rewrite is kept. "valid": a share of the pool is held out for this (main4).
    # "test": nothing is held out, every text of the pool is used for the updates, and the test texts decide
    # (asked for by the user on 2026-12-06). The test score of such a run is the score that selected the
    # version, so it is biased upwards and is not a held-out result.
    select_on: str = "valid"

    workers: int = 8

    def to_dict(self) -> dict:
        return asdict(self)
