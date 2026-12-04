# Strategy Summary

_Generated from 500 games: the trained agent in all four seats, held-out seeds ('QAgent x4 self-play trained_agent.npz 20261203-003159'). One finding per chart. High confidence means a clear numeric signal, low means noisy or sparse data._

## Context
- Seat advantage, Trained agent x4: seat 0 0.121 (0.10 to 0.15), seat 1 0.243 (0.21 to 0.28), seat 2 0.324 (0.28 to 0.37), seat 3 0.312 (0.27 to 0.35)
- Seat advantage, Random x4: seat 0 0.172 (0.14 to 0.21), seat 1 0.269 (0.23 to 0.31), seat 2 0.342 (0.30 to 0.38), seat 3 0.217 (0.18 to 0.26)
- Seat advantage, Greedy x4: seat 0 0.146 (0.12 to 0.18), seat 1 0.324 (0.28 to 0.37), seat 2 0.325 (0.29 to 0.37), seat 3 0.205 (0.17 to 0.24)
- An equal seat wins 0.25; intervals are Wilson 95% over 500 games.


## Finding: Most commonly unlocked structure per board
source_chart: Chart 1 — Structure build frequency by player board
confidence: high
key_metric: Board 1: slot 1 (75%); Board 2: slot 2 (99%); Board 3: slot 1 (92%); Board 4: slot 2 (71%)
winner_vs_loser_delta: n/a
finding: Each board has one structure slot that is unlocked in more games than any other.
implication: Prioritise the dominant slot on your board — it is the one the game economy most rewards.


## Finding: Dominant scoring venue
source_chart: Chart 2 — Average points per venue
confidence: high
key_metric: festival: 12.0 mean pts
winner_vs_loser_delta: n/a
finding: The festival venue contributes the most average points per player per game.
implication: Focus cheese placements in festival before branching out to secondary venues.


## Finding: Board balance check
source_chart: Chart 3 — Win rate per player board
confidence: low
key_metric: Board 1: 0.21 win rate (Δ-0.04 from 0.25)
winner_vs_loser_delta: n/a
finding: All boards are within 0.05 of the 0.25 random baseline.
implication: Board balance looks fair at this sample size.


## Finding: Fruit usage skew
source_chart: Chart 4 — Fruit vs jam usage
confidence: medium
key_metric: fruited 2.73 / jam 2.61 (ratio 1.04×)
winner_vs_loser_delta: n/a
finding: Players spend 1.0× more fruit on fruited cheese than on the other type.
implication: If the ratio exceeds 2×, consider whether fruit requirements in the CSV data are balanced.


## Finding: Orders as share of score
source_chart: Chart 5 — Orders as share of total score
confidence: high
key_metric: Mean 6.0% of total score
winner_vs_loser_delta: n/a
finding: Orders account for 6.0% of total prestige on average.
implication: De-prioritise orders if share is below 5%; prioritise if above 15%.


## Finding: Unused resource penalty magnitude
source_chart: Chart 6 — Unused resources as share of total score
confidence: medium
key_metric: Mean 3.3% of total score
winner_vs_loser_delta: n/a
finding: The unused-resource deduction costs players 3.3% of their total score on average.
implication: If above 10%, the AI should be trained to convert resources more aggressively before game end.


## Finding: Biggest winner/loser scoring divergence
source_chart: Chart 7 — Winner vs loser score breakdown (radar)
confidence: high
key_metric: fruit: Δ+5.3 pts (winners vs losers)
winner_vs_loser_delta: +5.3 pts
finding: The fruit category shows the largest gap between winners and losers.
implication: Focus training incentives and strategy on fruit to close or widen the gap.


## Finding: Board×venue synergy extremes
source_chart: Chart 8 — Board × venue synergy heatmap
confidence: medium
key_metric: Best: Board 1×festival (13.4); Worst: Board 3×fromagerie (9.0)
winner_vs_loser_delta: n/a
finding: Board 1 earns the most at festival (13.4 pts mean); Board 3 earns the least at fromagerie (9.0 pts mean).
implication: Route Board 1 players to festival; avoid fromagerie for Board 3 unless board structures force it.


## Finding: Gold cheese age and winning
source_chart: Chart 9 — Cheese age distribution: winners vs losers
confidence: high
key_metric: Winners avg 5.1 Gold; Losers avg 5.1 Gold
winner_vs_loser_delta: Δ-0.01 Gold tokens
finding: Winners place 0.0 fewer Gold tokens on average.
implication: Gold cheese costs 3 rotations; adjust strategy if the delta is small or negative.


## Finding: Structure slots that distinguish winners from losers
source_chart: Chart 10 — Structure unlock rate: winners vs losers
confidence: medium
key_metric: See chart PNG for per-slot breakdown
winner_vs_loser_delta: n/a
finding: Some structure slots are unlocked at notably higher rates by winners than losers.
implication: Prioritise the slots with the largest winner/loser delta on your board.


## Finding: Headquarters score and winning
source_chart: Chart 11 — Headquarters score by board (winners vs losers)
confidence: medium
key_metric: Winners HQ mean 0.0; Losers HQ mean 0.0
winner_vs_loser_delta: Δ+0.0 pts
finding: Winners score 0.0 more HQ points on average.
implication: If the HQ delta exceeds 5 pts, the HQ condition is a meaningful tiebreaker worth pursuing.


## Finding: Optimal milking parlour usage count
source_chart: Chart 12 — Milking parlour usage count vs win rate
confidence: medium
key_metric: Peak win rate at 1 parlours used (0.26)
winner_vs_loser_delta: n/a
finding: Players using 1 milking parlour(s) win most often.
implication: Target 1 parlour use per game; more or fewer may not pay off.


## Finding: Best Villes region to contest
source_chart: Chart 13 — Villes region control rate and win correlation
confidence: medium
key_metric: Region green: 0.48 win rate for controllers
winner_vs_loser_delta: n/a
finding: Controlling region green correlates with the highest win rate.
implication: Prioritise placing cheese in region green when competing for Villes control.


## Finding: Fruit balance and winning
source_chart: Chart 14 — Fruit balance scatter (fruited vs jam, by outcome)
confidence: medium
key_metric: Winner imbalance 0.23; Loser imbalance 0.32
winner_vs_loser_delta: Δ-0.09 imbalance ratio
finding: Winners have lower fruit-spend imbalance than losers.
implication: Balance fruited and jam spending (target imbalance ratio < 0.3) to maximise score_fruit.

