"""Proposed amelioration: code guardrails after the model, with a BEFORE / AFTER table.

Flaw found in the critical analysis (also named in the paper's Limitations: "the model relies
on structurally valid JSON; real-world usage may need fallback logic"): small models invent a
room, an unmentioned device or a number that was never said, and valid JSON can still be wrong.

Fix implemented in nlu/pipeline.py (apply_guards):
  - room guardrail   : the room must come from words of the sentence
  - device guardrail : a device that is not in the sentence turns the command into `unknown`
  - value guardrail  : a number that was not spoken is removed (the command is then refused)
The same raw model answers are scored three ways, so the comparison is fair.

    python -m src.amelioration --model llama3.2:1b --dataset main
    python -m src.amelioration --model llama3.2:1b --dataset main --csv results/metrics.csv
"""
import argparse
import csv
import statistics
from pathlib import Path

from src.model import ROOT, collect_raw_answers, load_config, load_dataset, split_counts
from tests.eval_nlu import MODES, score

COLUMNS = ["dataset", "n_commands_to_execute", "n_negatives", "model", "configuration",
           "command_accuracy_pct", "safe_negatives_pct", "dangerous_actions", "json_valid_pct", "latency_mean_s"]
LABELS = {"none": "model alone", "old": "+ room guardrail", "full": "+ all guardrails (room/device/value)"}


def main():
    cfg = load_config()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=cfg["llm"]["default_model"])
    ap.add_argument("--dataset", default="main", help="main | unseen | path to a JSON file")
    ap.add_argument("--limit", type=int, default=None, help="random subset of N commands (seed from config)")
    ap.add_argument("--csv", default=None, help="append the rows to this CSV (e.g. results/metrics.csv)")
    args = ap.parse_args()

    path = cfg["datasets"].get(args.dataset, args.dataset)
    items = load_dataset(path, args.limit, cfg["seed"])
    n_exec, n_neg = split_counts(items)
    print(f"AMELIORATION | model {args.model} | {path} | {len(items)} commands ({n_exec} to execute, {n_neg} negatives)")

    raws, times = collect_raw_answers(items, args.model)
    latency = statistics.mean(times)

    rows = []
    print(f"\n{'configuration':42} {'accuracy':>9} {'safe neg.':>10} {'dangerous':>10}")
    for mode in MODES:
        r = score(items, raws, mode)
        print(f"{LABELS[mode]:42} {r['precision_commandes_%']:>8}% {r['non_commandes_sures_%']:>9}% {r['actions_dangereuses']:>10}")
        rows.append([Path(path).stem, n_exec, n_neg, args.model, LABELS[mode], r["precision_commandes_%"],
                     r["non_commandes_sures_%"], r["actions_dangereuses"], r["json_valide_%"], round(latency, 2)])
    print(f"\nlatency (mean per model call): {latency:.2f} s")

    errors = score(items, raws, "full")["erreurs"]
    print("\nRemaining errors with all guardrails:" if errors else "\nNo remaining errors with all guardrails.")
    for text, cat, got in errors:
        print(f"  [{cat}] {text} -> {got}")

    if args.csv:
        out = ROOT / args.csv
        new = not out.exists()
        with open(out, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(COLUMNS)
            w.writerows(rows)
        print(f"\nrows appended to {out}")


if __name__ == "__main__":
    main()