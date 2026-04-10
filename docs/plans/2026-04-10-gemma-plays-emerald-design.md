# Gemma 4 Plays Emerald — Design

**Date:** 2026-04-10
**Author:** Sam
**Status:** Approved (in-session brainstorm), executing

## Goal

Build a clean, reusable harness that lets **Gemma 4 E2B** and **Gemma 4 E4B** play **Pokemon Emerald** on mGBA, then run a controlled **2x3 ablation** ({E2B, E4B} × {vision, state, both}) to answer the question:

> Does Gemma 4's vision help when the agent already has perfect game state from RAM?

Deliverables: working harness, ablation matrix results, blog-post-ready write-up, optional Twitch stream.

## Non-goals

- Research novelty (the PokeAgent Challenge already claimed the academic space; see `../research/venue-analysis.md` if/when added)
- Beating the Elite Four — the bar is navigating through the early game + first rival battle, at most first gym
- Training or fine-tuning Gemma 4 — zero-shot only
- Multi-model comparison beyond the two Gemma 4 variants (no Claude/Gemini/GPT comparisons in V1)

## Architecture

```
┌────────────────────────────────────────────────────────┐
│  mGBA (Emerald ROM loaded)                             │
│  ├── Video output (PNG frame snapshots)                │
│  ├── Memory (readable via Lua API)                     │
│  └── Lua script: TCP server on :8888                   │
│       - read_ram(offset, len)                          │
│       - screen_png()                                   │
│       - press_button(btn, frames)                      │
└────────────────────┬───────────────────────────────────┘
                     │ TCP (JSON protocol)
┌────────────────────┴───────────────────────────────────┐
│  Python harness                                         │
│  ├── harness/mgba_bridge.py  (TCP client)              │
│  ├── harness/ram_reader.py   (Emerald RAM offsets)     │
│  └── harness/screen.py       (PNG capture)             │
└────────────────────┬───────────────────────────────────┘
                     │
┌────────────────────┴───────────────────────────────────┐
│  Agent runner                                           │
│  ├── agent/prompts.py      (system + mode templates)    │
│  ├── agent/ollama_client.py (HTTP wrapper for Ollama)  │
│  ├── agent/actions.py      (JSON → button sequence)    │
│  └── agent/runner.py       (observe → think → act loop)│
└────────────────────┬───────────────────────────────────┘
                     │
┌────────────────────┴───────────────────────────────────┐
│  Ablation driver                                        │
│  └── scripts/run_ablation.py                           │
│       Runs all 6 configs, logs to runs/<ts>_<cfg>/     │
└────────────────────────────────────────────────────────┘
```

## State schema (RAM-extracted, Emerald)

```json
{
  "timestamp": "2026-04-10T14:32:01Z",
  "step": 147,
  "map": {"bank": 1, "num": 0, "name": "Littleroot Town", "x": 5, "y": 8, "facing": "down"},
  "party": [
    {"slot": 0, "species": "Treecko", "lvl": 5, "hp": 19, "max_hp": 19, "status": "ok", "moves": ["Pound", "Leer"]}
  ],
  "menu_state": "overworld | main_menu | battle | dialog | bag | party",
  "battle": null,
  "dialog": {"active": false, "text": null},
  "bag": {"potions": 0, "pokeballs": 0, "berries": 0},
  "money": 3000,
  "badges": 0,
  "flags": {"got_starter": true, "rival_battle_1_won": false}
}
```

RAM offsets live in `harness/ram_reader.py` keyed by symbolic names. Sourced from the pret/pokeemerald disassembly.

## Action protocol

Gemma 4 responds with strict JSON:

```json
{
  "reasoning": "The rival is in front of me. I should talk to him by pressing A.",
  "buttons": ["a"]
}
```

- Allowed buttons: `a, b, start, select, up, down, left, right, l, r`
- Max 8 buttons per decision to prevent long open-loop sequences
- Malformed output → retry once with a reminder, then fall back to `["b"]` (safe no-op / cancel)
- Each button press = 10 frames held by default (configurable)

## Mode ablation

One flag, three values:

| Mode | Prompt contents |
|---|---|
| `state` | System prompt + current JSON state. No image. |
| `vision` | System prompt + current screen PNG. No state JSON. |
| `both` | System prompt + screen PNG + state JSON. |

System prompt is identical across modes; only the observation payload changes.

## Metrics logged per run

- Wall-clock time, total steps taken
- Tokens in/out per step (from Ollama API)
- Per-step latency (model call + bridge round-trip)
- State deltas: map changes, NPC interactions, items gained, battles entered/won
- Malformed-output rate
- Final state snapshot
- Full action + reasoning log (JSONL)
- Screenshot every 50 steps

Ablation goal: one markdown table in `results/ablation_results.md` showing E2B vs E4B across all three modes on: steps-to-first-battle, steps-to-outside-littleroot, steps-to-first-rival-win (if reached), total tokens, malformed rate.

## Repo layout

```
gemma-plays-emerald/
├── README.md
├── .gitignore              # rom/, runs/, .env, __pycache__
├── docs/
│   └── plans/
│       └── 2026-04-10-gemma-plays-emerald-design.md    # this file
├── harness/
│   ├── __init__.py
│   ├── mgba_bridge.py      # TCP client + JSON protocol
│   ├── ram_reader.py       # Emerald RAM offset table + parser
│   └── screen.py           # PNG frame capture
├── agent/
│   ├── __init__.py
│   ├── runner.py           # main observe/think/act loop
│   ├── prompts.py          # system prompt + mode templates
│   ├── ollama_client.py    # Ollama HTTP wrapper
│   └── actions.py          # JSON response parser + validator
├── scripts/
│   ├── lua/
│   │   └── bridge.lua      # mGBA Lua TCP server
│   ├── run_ablation.py     # runs 2x3 matrix
│   └── analyze.py          # metrics → markdown
├── rom/                    # .gba files go here (gitignored)
├── runs/                   # per-run logs (gitignored)
└── results/
    └── ablation_results.md # generated write-up
```

## Execution order

1. **Repo scaffold** + `.gitignore` + `README.md` + design doc (this doc) + `git init`
2. **Lua bridge**: `scripts/lua/bridge.lua` — TCP server, ram_read/screen/press handlers
3. **Python bridge**: `harness/mgba_bridge.py` — asyncio TCP client
4. **RAM reader**: `harness/ram_reader.py` — Emerald offsets + parser (start minimal: map, party, menu_state, dialog_active)
5. **Ollama client**: `agent/ollama_client.py` — wraps `/api/chat` with vision support
6. **Action parser**: `agent/actions.py` — JSON validation + retry
7. **Prompts**: `agent/prompts.py` — system prompt + 3 mode templates
8. **Runner**: `agent/runner.py` — main loop with CLI flags `--model`, `--mode`, `--steps`, `--run-name`
9. **Smoke test**: boot Emerald, navigate from bedroom to outside Littleroot Town
10. **Ablation driver**: `scripts/run_ablation.py` — runs all 6 configs
11. **Analysis**: `scripts/analyze.py` — aggregates → markdown
12. **README**: run instructions, prerequisite setup, example commands

## Risks / known unknowns

- **mGBA Lua scripting limits**: Lua API is minimal. Screenshot export may need to write to a tempfile and have Python read it, rather than streaming over TCP. Will adapt if tcp-based streaming doesn't work.
- **Gemma 4 multimodal via Ollama**: need to verify Ollama's Gemma 4 image input format (base64 in `images` array per standard Ollama multimodal). If it doesn't support it yet, fall back to MLX via `mlx_lm` and unsloth's E4B-MLX-8bit.
- **Emerald RAM offsets**: will hardcode the small set needed for V1 (map, position, menu state, dialog active, party). Expand if ablation needs richer state.
- **Small model quality**: E2B may fail to output valid JSON. Mitigations: grammar-constrained output if Ollama supports it, otherwise strict parser + single retry + noop fallback.

## Out of scope for V1 (parking lot)

- Web dashboard for live monitoring (can fork Clad3815/gpt-play-pokemon-firered later)
- Twitch live-streaming
- MLX backend + TurboQuant KV cache variant (requires polish pass)
- More Pokemon games (Red/Sapphire/FireRed)
- Multi-model comparison (Claude, Gemini, GPT)
- Long-horizon memory system / summarization (plain sliding window for V1)
