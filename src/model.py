"""Model layer: local LLM call, parsing and validation, WITHOUT guardrails.

This file is the "baseline" of the project: what a small model gives on its own.
It reuses the implementation in nlu/ (prompt, Ollama call, Pydantic schema) and adds
the helpers shared by baseline_eval.py and amelioration.py.

Mapping to the reference paper (Birkmose et al., WNUT 2025):
  - Sec. 3    task: request x -> JSON action y        -> nlu/prompts.py, nlu/schema.py
  - Sec. 3.3  "parse the output ... any mismatch or
               invalid JSON is an error"              -> parse_and_validate() below
  - Sec. 4.3  mean inference time per query           -> collect_raw_answers()
"""
import json
import random
import time
from pathlib import Path

import yaml
from pydantic import ValidationError

import nlu.extractor as extractor
from nlu.schema import Command

ROOT = Path(__file__).resolve().parent.parent


def load_config(path="configs/default.yaml") -> dict:
    with open(ROOT / path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_dataset(path, limit=None, seed=42) -> list:
    """Labeled commands. `limit` takes a reproducible random subset (seeded)."""
    p = Path(path)
    p = p if p.is_absolute() else ROOT / p
    with open(p, encoding="utf-8") as f:
        items = json.load(f)
    if limit and limit < len(items):
        items = random.Random(seed).sample(items, limit)
    return items


def set_model(name: str) -> None:
    extractor.MODEL = name


def parse_and_validate(raw: str):
    """Baseline decoding: json.loads then Pydantic. Returns (Command | None, error)."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None, "invalid_json"
    try:
        return Command.model_validate(data), None
    except ValidationError as e:
        return None, e.errors()[0]["msg"]


def collect_raw_answers(items, model: str):
    """Send each sentence once to the model (temperature 0). Returns (raw answers, seconds)."""
    set_model(model)
    extractor.get_raw_json("Hello.")  # warm-up: loads the model into memory
    raws, times = [], []
    for i, item in enumerate(items, 1):
        start = time.perf_counter()
        raws.append(extractor.get_raw_json(item["text"]))
        times.append(time.perf_counter() - start)
        print(f"  {i}/{len(items)}", end="\r")
    print()
    return raws, times


def split_counts(items):
    to_execute = sum(1 for i in items if i["expected"] is not None)
    return to_execute, len(items) - to_execute