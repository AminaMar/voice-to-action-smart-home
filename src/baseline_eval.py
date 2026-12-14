"""Baseline benchmark: the model ALONE (no guardrails).

Reproduces the "model alone" rows of the report tables.
Metric (paper Sec. 3.3): exact match of the structured output, here the 4 fields
intent / device / room / value. Latency: mean time of one model call (paper Sec. 4.3).

    python -m src.baseline_eval --model llama3.2:1b --dataset main
    python -m src.baseline_eval --model llama3.2:3b --dataset unseen
    python -m src.baseline_eval --limit 10        # quick run for a live demo
"""
import argparse
import statistics

from src.model import collect_raw_answers, load_config, load_dataset, split_counts
from tests.eval_nlu import score


def main():
    cfg = load_config()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=cfg["llm"]["default_model"])
    ap.add_argument("--dataset", default="main", help="main | unseen | path to a JSON file")
    ap.add_argument("--limit", type=int, default=None, help="random subset of N commands (seed from config)")
    args = ap.parse_args()

    path = cfg["datasets"].get(args.dataset, args.dataset)
    items = load_dataset(path, args.limit, cfg["seed"])
    n_exec, n_neg = split_counts(items)
    print(f"BASELINE | model {args.model} | {path} | {len(items)} commands ({n_exec} to execute, {n_neg} negatives)")

    raws, times = collect_raw_answers(items, args.model)
    r = score(items, raws, "none")
    print(f"\nModel alone (no guardrails)")
    print(f"  command accuracy      : {r['precision_commandes_%']} %")
    print(f"  safe negatives        : {r['non_commandes_sures_%']} %")
    print(f"  dangerous actions     : {r['actions_dangereuses']}")
    print(f"  valid JSON            : {r['json_valide_%']} %")
    print(f"  latency (mean per call): {statistics.mean(times):.2f} s")


if __name__ == "__main__":
    main()