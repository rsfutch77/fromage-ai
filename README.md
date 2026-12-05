# Fromage

A reinforcement learning agent that learns to play **Fromage**, a 4-player cheese-making strategy board game, using Q-learning with self-play.

## Overview

Players compete across four venues (Fromagerie, Bistro, Villes, Festival) by placing cheese tokens, fulfilling orders, and managing resources. The agent learns entirely through self-play against copies of itself. It values each legal move by simulating it and scoring the resulting position with a linear function over a 292-feature state encoding. No deep learning frameworks are used, just numpy. A parallel hyperparameter sweep ranks training settings against a fixed reference opponent.

## Headline Results

The trained agent beats both reference opponents over 500 held-out games per opponent, with the agent rotated through all four seats:

| Opponents (x3) | Win rate | Wilson 95% | Points over opponents |
|---|---|---|---|
| Random | 0.996 | 0.986 to 0.999 | +43.3 |
| Greedy (best immediate points each turn) | 0.804 | 0.767 to 0.836 | +18.4 |

An equal player wins 0.25. Greedy alone wins 0.875 against three random players, so it is the bar that matters. The model was trained for 6000 self-play games with `output/m12_check/config_mc_a0.0003.json` and seed 8 (`output/random_setup/seeds_g6k/s8/_out/models/trained_agent.npz`). It is the median of 16 seeds, whose win rates against greedy run from 0.772 to 0.846, so the headline is not the best of several runs. Training for 12000 games gives the same result (median 0.823, mean 0.809 against 0.806), and the win rate stops rising at about 2500 games (`plans1_project/5-research-goals.md`). The agent's own tie-breaks between equal moves are not reseeded for evaluation, so evaluating this model a second time gave 0.824 (0.788 to 0.855).

### What the trained agent's games say

From 500 games with the trained agent in all four seats (`output/strategy_summary.md`):

- **Bistro is the biggest scoring venue**, at 12.3 points per player per game.
- **Fruit separates winners from losers more than any other category**: winners score 6.3 more fruit points than losers.
- **Winners keep fruit spending balanced** between fruited and jam cheese (imbalance 0.19, against 0.25 for losers).
- **Gold cheese count does not decide games**: winners place 5.3 Gold tokens and losers 5.2.
- **Orders and the unused-resource penalty are small**, 4.5% of a player's score each.

These are correlations among players running the same policy: they show which positions lead to wins, not which choices cause them.

**Seats.** `setup_game` draws the board orientation per game, so each seat starts facing a random venue with random starting resources. With random or greedy play in every seat, each seat wins between 0.21 and 0.29 over 500 games, close to the 0.25 equal share. With the trained agent in every seat, win rate falls with turn order: seat 0 wins 0.329 (0.29 to 0.37) and seat 3 0.180 (0.15 to 0.22). Whether moving first matters more between stronger players is open (requirement 14.7.6). The starting resource still matters: a player who starts with 2 Orders wins less often than one who starts with 2 Fruit (requirement 14.7.5). The evaluation above rotates the agent through every seat.

<p align="center">
  <img src="output/plots/chart_02_points_per_venue.png" alt="Points per venue" width="420"/>
  &nbsp;&nbsp;
  <img src="output/plots/chart_07_winner_vs_loser_radar.png" alt="Winner vs loser radar" width="420"/>
  &nbsp;&nbsp;
  <img src="output/plots/chart_L2_win_rate_vs_training.png" alt="Win rate during training" width="420"/>
</p>

### How it works

- **Afterstate values**: for each legal move the agent applies it and scores the result as `points banked now + V(resulting position)`, where `V` estimates the points still to come. Moves are told apart by what they do, never by their position in the move list.
- **State encoder**: converts the game state (board positions, scores, resources, opponents) into a 292-feature vector.
- **Learning**: after each self-play game, `V` is moved towards the points each player actually went on to score (Monte Carlo targets), with epsilon-greedy exploration.
- **Evaluation**: held-out seeds that training never sees, the agent rotated through all four seats, shared wins split, and a Wilson 95% interval on every win rate. Every result is reported against both random and greedy opponents.

## Setup

```bash
pip install -r requirements.txt
```

Requires Python 3.10+.

## Usage

### Train an agent

```bash
python -m src.train --games 6000 --eval-games 200 --learning-plots --out output/
```

This trains for 6000 self-play games with `config/agent_config.json`, evaluates against random and greedy opponents, and writes learning charts and `hyperparameter_signals.csv` to `output/`.

Key flags:
- `--games N`: number of training games (default: 6000)
- `--config PATH`: agent config (default: `config/agent_config.json`)
- `--eval-games N`: evaluation games per opponent type, and self-play games for `--charts` (default: 500)
- `--charts`: play the trained agent in all four seats and generate the strategy charts and summary from those games
- `--learning-plots`: training curves and hyperparameter signals
- `--out DIR`: output directory for plots and logs

The trained model is saved to the config's `model_save_dir` (default `models/trained_agent.npz`). Models saved before the afterstate encoding cannot be loaded and must be retrained.

### Evaluate a saved model and regenerate the strategy charts

```bash
python -m src.train --model models/trained_agent.npz --eval-games 500 --charts
```

### Run baseline analysis (random vs random)

```bash
python -m src.analyze --games 500 --charts --out output/
```

### Run hyperparameter sweep

```bash
python -m src.sweep --config config/sweep_config.json --out output/
```

Settings are ranked by the median win rate of their repeats against greedy. Runs whose value function diverged or went dead rank last. The summary carries pooled Wilson intervals and a best-of-N adjusted win rate, and `sweep_importance.csv` reports which parameters matter (permutation test).

### Run tests

```bash
pytest
```

## Configuration

All configuration is in `config/`:

- **`agent_config.json`**: learning rate, epsilon schedule, `value_target` (`monte_carlo` or `td0`), `reward_mode` (`score` or `margin`), network mode
- **`simulation_config.json`**: game simulation settings (max turns, action limits, log level)
- **`sweep_config.json`**: hyperparameter grid, repeats and evaluation sizes

## Project structure

```
src/
  game/       # Game engine: state, actions, board, scoring, simulation
  ai/         # Q-learning agent, greedy and random agents, evaluation, training loop
  analysis/   # Batch runner, results DB, statistics, plots, exports, sweep statistics
  train.py    # Entry point: train and evaluate
  analyze.py  # Entry point: baseline analysis
  sweep.py    # Entry point: hyperparameter sweep
config/       # JSON configuration files
data/         # Game data (CSVs defining board layouts, scoring rules, etc.)
models/       # Saved agent weights (.npz)
tests/        # Pytest test suite
```

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.
