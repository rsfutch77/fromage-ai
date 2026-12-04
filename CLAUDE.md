# Fromage-ML — Claude Instructions

## Bash Tool Rules
- Do NOT write Python code inside Bash tool calls (no `python -c`, no inline scripts)
- To run Python: create a dedicated `.py` file, then call it with `python path/to/file.py`

## Code Style
- Keep files under ~500 lines where possible
- Dependency direction is strict: `game/` ← `ai/` ← `analysis/` ← `ui/`; never import upward
- No wildcard imports (`from module import *`)
- Raise `IllegalActionError` for illegal game states — never silently ignore them
- Use Python `logging`, not bare `print`, for all diagnostic output

## Workflow
- Milestone workflow: write milestone → plan review → implement → check off → code review → user test
- All game data lives in `data/` as CSVs; load via `GameDataLoader`, never hardcode game constants
- Config lives in `config/` as JSON files (`simulation_config.json`, `agent_config.json`)
- State is never mutated in place — all game functions return new `GameState` instances
- Entry points: `src/train.py`, `src/recommend.py`, `src/analyze.py`
- Run tests with `pytest` from the project root (config in `pytest.ini`)
- Follow-ups become `[ ]` items in `plans1_project/2-requirements.md`, under the section they belong to, with the next free number there. Not in prose, not only in a chat message.
- Comments and docs state present-tense facts about the code, not a record of how it got there. No em-dashes in new text.
- Long runs go in the background and write to `output/`, never to the terminal.
- Tests write only to temporary directories, never to `output/` or `models/`.

## Machine Budget
- 20 logical cores. Use 19 workers, never 20, so one core stays free.

## Measurement
- Every win rate is reported with a Wilson 95% interval next to the 0.25 equal share (`src/ai/evaluation.py`).
- Evaluation uses held-out seeds (`EVAL_SEED_BASE` upwards; training uses 1..N) and rotates the evaluated agent through all four seats.
- `GreedyAgent` (one-ply, immediate partial score) is the fixed anchor. Beating random proves little: greedy alone wins about 0.875 against three random players.

## Key Design Decisions
- Always 4 players — no variable player count logic anywhere
- Board rotation IS the aging mechanic — no separate age counter needed
- `direction` column in CSVs = age tier (Bronze/Silver/Gold); rename to `age` on load
- `setup_game` draws the starting `rotation_index` and the `resource_tile_orientation` per game (rulebook setup). Fixing them gives each seat the same starting venue and resources every game and a seat advantage of up to 0.2 in win rate.
- Customer token arrangement is fixed (not randomized) per `data/customer_tokens.csv`
- Order cards are generated programmatically (4 per type×age = 36 total), not loaded from CSV
- Q-learning only — numpy, no PyTorch/TensorFlow
- The agent values a move by simulating it: `Q(s, a) = partial_score(a') - partial_score(s) + V(a')` over the afterstate `a'`. A move's position in the legal list is never a feature.
- Value targets are Monte Carlo by default (`value_target: "monte_carlo"`): the final result minus the afterstate's banked points. Bootstrapping on the max over many afterstate values with gamma 1 (`"td0"`) diverged in milestone 12. Ties among best moves are broken at random, so an untrained agent plays as greedy.
- Score, not margin, is the default reward: margin was slightly worse against greedy in milestone 12 (`plans1_project/5-research-goals.md`).
