"""Aggregate run logs into a markdown ablation summary."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


def summarize_run(run_dir: Path) -> dict[str, Any] | None:
    log_path = run_dir / "steps.jsonl"
    if not log_path.exists():
        return None

    steps = 0
    tokens_in = 0
    tokens_out = 0
    latency_total = 0.0
    malformed = 0
    last_state: dict[str, Any] | None = None
    map_changes = 0
    last_map_key: tuple[int, int] | None = None
    button_histogram: dict[str, int] = defaultdict(int)

    with log_path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            steps += 1
            tokens_in += int(rec.get("tokens_in", 0) or 0)
            tokens_out += int(rec.get("tokens_out", 0) or 0)
            latency_total += float(rec.get("latency_ms", 0.0) or 0.0)
            if rec.get("malformed"):
                malformed += 1
            state = rec.get("state") or {}
            last_state = state
            m = state.get("map") or {}
            map_key = (int(m.get("group", -1)), int(m.get("num", -1)))
            if last_map_key is not None and map_key != last_map_key:
                map_changes += 1
            last_map_key = map_key
            for b in (rec.get("action") or {}).get("buttons", []):
                button_histogram[str(b)] += 1

    return {
        "steps": steps,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "avg_latency_ms": latency_total / max(steps, 1),
        "malformed_rate": malformed / max(steps, 1),
        "map_changes": map_changes,
        "final_state": last_state,
        "button_histogram": dict(button_histogram),
    }


def _parse_run_dir_name(name: str) -> tuple[str, str] | None:
    """Return (model, mode) from a run directory name or None if unknown."""
    # format: <ts>_<model-with-dash>_<mode>_<run-name...>
    parts = name.split("_")
    if len(parts) < 3:
        return None
    model_tag = parts[1]
    mode = parts[2]
    model = model_tag.replace("-", ":", 1)
    return model, mode


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs-dir", default="runs")
    parser.add_argument("--out", default="results/ablation_results.md")
    args = parser.parse_args()

    runs_dir = Path(args.runs_dir)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not runs_dir.exists():
        print(f"[analyze] runs dir not found: {runs_dir}")
        out_path.write_text("# No runs found yet.\n")
        return

    rows: list[tuple[str, str, dict[str, Any], str]] = []
    for d in sorted(runs_dir.iterdir()):
        if not d.is_dir():
            continue
        summary = summarize_run(d)
        if summary is None:
            continue
        meta = _parse_run_dir_name(d.name)
        if meta is None:
            continue
        model, mode = meta
        rows.append((model, mode, summary, d.name))

    lines: list[str] = [
        "# Gemma 4 Plays Emerald -- Ablation Results",
        "",
        "One row per run. Same ROM, same starting save state across cells.",
        "Map changes is a coarse proxy for progress (each map transition counts).",
        "",
        (
            "| Model | Mode | Steps | Map changes | Avg latency (ms) | "
            "Tokens in | Tokens out | Malformed rate |"
        ),
        (
            "|-------|------|-------|-------------|------------------|"
            "-----------|------------|----------------|"
        ),
    ]
    for model, mode, s, _name in rows:
        lines.append(
            f"| {model} | {mode} | {s['steps']} | {s['map_changes']} | "
            f"{s['avg_latency_ms']:.0f} | {s['tokens_in']} | "
            f"{s['tokens_out']} | {s['malformed_rate']:.1%} |"
        )
    lines.append("")
    lines.append("## Button usage")
    lines.append("")
    for model, mode, s, _name in rows:
        hist = s.get("button_histogram") or {}
        if not hist:
            continue
        total = sum(hist.values()) or 1
        parts = ", ".join(
            f"{k}={v} ({v / total:.0%})"
            for k, v in sorted(hist.items(), key=lambda kv: -kv[1])
        )
        lines.append(f"- **{model} / {mode}**: {parts}")
    lines.append("")

    out_path.write_text("\n".join(lines))
    print(f"[analyze] wrote {out_path}")


if __name__ == "__main__":
    main()
