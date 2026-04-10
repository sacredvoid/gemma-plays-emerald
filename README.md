# Gemma 4 Plays Emerald

A local, laptop-friendly harness that lets **Gemma 4 E2B** and **Gemma 4 E4B** play **Pokémon Emerald** through mGBA, with a clean **vision vs. RAM-state ablation** so you can tell whether Gemma 4's multimodal eyes actually help when the agent already has perfect game state.

> Claude and Gemini played Pokémon with frontier cloud models.
> Gemma 4 E4B runs on your MacBook. What can a sub-10B multimodal model do with the same game?

## The setup

- **Emulator:** mGBA with Lua scripting
- **Bridge:** Lua TCP server ↔ Python asyncio client
- **State:** extracted from RAM at known Pokémon Emerald offsets (map, party, position, menu state, dialog, flags) + optional PNG screenshots
- **Model backend:** Ollama (`gemma4:e2b`, `gemma4:e4b`) served locally
- **Ablation:** one flag toggles input modality — `--mode={state,vision,both}`

## 2x3 ablation matrix

The harness is built around one question: does vision help when the agent already has perfect state?

|        | State only | Vision only | Both |
|--------|-----------|-------------|------|
| **E2B** | run 1     | run 2       | run 3 |
| **E4B** | run 4     | run 5       | run 6 |

Each cell runs for a fixed step budget. Metrics logged per cell:
- Steps to first battle / outside Littleroot / first rival win
- Wall-clock time and per-step latency
- Tokens in/out per step
- Malformed-output rate
- State deltas (map changes, items, battles)

Results get aggregated into `results/ablation_results.md` as a blog-post-ready write-up.

## Prerequisites

1. **mGBA 0.10+** with Lua scripting (`brew install mgba`)
2. **Ollama** (`brew install ollama`) with the two Gemma 4 models pulled:
   ```bash
   ollama pull gemma4:e2b
   ollama pull gemma4:e4b
   ```
3. **Python 3.11+**
4. **A legally-obtained Pokémon Emerald ROM** placed at `rom/emerald.gba`. This repo does not ship ROMs.

## Quick start

```bash
# install Python deps
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# start mGBA with the Lua bridge script
mgba-qt --script scripts/lua/bridge.lua rom/emerald.gba

# in another terminal, run the agent
python -m agent.runner --model gemma4:e4b --mode both --steps 500 --run-name smoke-test
```

To run the full ablation:

```bash
python scripts/run_ablation.py --steps 500
python scripts/analyze.py  # writes results/ablation_results.md
```

## Repo layout

```
gemma-plays-emerald/
├── docs/plans/            # design docs
├── harness/               # mGBA bridge + RAM reader + screen capture
├── agent/                 # runner, prompts, Ollama client, action parser
├── scripts/
│   ├── lua/               # mGBA Lua TCP server
│   ├── run_ablation.py    # runs the 2x3 matrix
│   └── analyze.py         # generates the results markdown
├── rom/                   # gitignored — your .gba files go here
├── runs/                  # gitignored — per-run logs and screenshots
└── results/               # ablation write-ups
```

## Design doc

Full architecture and design decisions: [docs/plans/2026-04-10-gemma-plays-emerald-design.md](docs/plans/2026-04-10-gemma-plays-emerald-design.md)

## Credit

This harness borrows ideas from:
- [PokéAgent Challenge](https://pokeagent.github.io/) (NeurIPS 2025) — RPG speedrun track and Emerald instrumentation
- [GeminiPlaysPokemonLive](https://github.com/nichosta/GeminiPlaysPokemonLive) — mGBA + LLM harness reference
- [PokeMCP](https://github.com/adamescj/PokeMCP) — RAM reader patterns
- [davidhershey/ClaudePlaysPokemonStarter](https://github.com/davidhershey/ClaudePlaysPokemonStarter) — agent loop reference
