# Strategy Summary

_Generated from 500 games: the trained agent in all four seats, held-out seeds ('QAgent x4 self-play trained_agent.npz 20261205-205454'). One finding per chart. High confidence means a clear numeric signal, low means noisy or sparse data._

## Context
- Seat advantage, Trained agent x4: seat 0 0.268 (0.23 to 0.31), seat 1 0.249 (0.21 to 0.29), seat 2 0.263 (0.23 to 0.30), seat 3 0.221 (0.19 to 0.26)
- Seat advantage, Random x4: seat 0 0.243 (0.21 to 0.28), seat 1 0.221 (0.19 to 0.26), seat 2 0.234 (0.20 to 0.27), seat 3 0.302 (0.26 to 0.34)
- Seat advantage, Greedy x4: seat 0 0.218 (0.18 to 0.26), seat 1 0.250 (0.21 to 0.29), seat 2 0.276 (0.24 to 0.32), seat 3 0.256 (0.22 to 0.30)
- An equal seat wins 0.25; intervals are Wilson 95% over 500 games.


## Finding: Most commonly unlocked structure per board
source_chart: Chart 1 — Structure build frequency by player board
confidence: high
key_metric: Board 1: slot 1 (69%); Board 2: slot 1 (100%); Board 3: slot 2 (100%); Board 4: slot 2 (80%)
winner_vs_loser_delta: n/a
finding: Each board has one structure slot that is unlocked in more games than any other.
implication: Prioritise the dominant slot on your board — it is the one the game economy most rewards.


## Finding: Dominant scoring venue
source_chart: Chart 2 — Average points per venue
confidence: high
key_metric: bistro: 12.0 mean pts
winner_vs_loser_delta: n/a
finding: The bistro venue contributes the most average points per player per game.
implication: Focus cheese placements in bistro before branching out to secondary venues.


## Finding: Board balance check
source_chart: Chart 3 — Win rate per player board
confidence: low
key_metric: Board 1: 0.27 win rate (Δ+0.02 from 0.25)
winner_vs_loser_delta: n/a
finding: All boards are within 0.05 of the 0.25 random baseline.
implication: Board balance looks fair at this sample size.


## Finding: Fruit usage skew
source_chart: Chart 4 — Fruit vs jam usage
confidence: medium
key_metric: fruited 2.79 / jam 2.94 (ratio 1.05×)
winner_vs_loser_delta: n/a
finding: Players spend 1.1× more fruit on jam cheese than on the other type.
implication: If the ratio exceeds 2×, consider whether fruit requirements in the CSV data are balanced.


## Finding: Orders as share of score
source_chart: Chart 5 — Orders as share of total score
confidence: high
key_metric: Mean 4.8% of total score
winner_vs_loser_delta: n/a
finding: Orders account for 4.8% of total prestige on average.
implication: De-prioritise orders if share is below 5%; prioritise if above 15%.


## Finding: Unused resource penalty magnitude
source_chart: Chart 6 — Unused resources as share of total score
confidence: medium
key_metric: Mean 4.5% of total score
winner_vs_loser_delta: n/a
finding: The unused-resource deduction costs players 4.5% of their total score on average.
implication: If above 10%, the AI should be trained to convert resources more aggressively before game end.


## Finding: Biggest winner/loser scoring divergence
source_chart: Chart 7 — Winner vs loser score breakdown (radar)
confidence: high
key_metric: fruit: Δ+7.1 pts (winners vs losers)
winner_vs_loser_delta: +7.1 pts
finding: The fruit category shows the largest gap between winners and losers.
implication: Focus training incentives and strategy on fruit to close or widen the gap.


## Finding: Board×venue synergy extremes
source_chart: Chart 8 — Board × venue synergy heatmap
confidence: medium
key_metric: Best: Board 2×fromagerie (13.2); Worst: Board 3×festival (10.5)
winner_vs_loser_delta: n/a
finding: Board 2 earns the most at fromagerie (13.2 pts mean); Board 3 earns the least at festival (10.5 pts mean).
implication: Route Board 2 players to fromagerie; avoid festival for Board 3 unless board structures force it.


## Finding: Gold cheese age and winning
source_chart: Chart 9 — Cheese age distribution: winners vs losers
confidence: high
key_metric: Winners avg 5.2 Gold; Losers avg 5.2 Gold
winner_vs_loser_delta: Δ+0.01 Gold tokens
finding: Winners place 0.0 more Gold tokens on average.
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
key_metric: Winners HQ mean 0.1; Losers HQ mean 0.0
winner_vs_loser_delta: Δ+0.1 pts
finding: Winners score 0.1 more HQ points on average.
implication: If the HQ delta exceeds 5 pts, the HQ condition is a meaningful tiebreaker worth pursuing.


## Finding: Optimal milking parlour usage count
source_chart: Chart 12 — Milking parlour usage count vs win rate
confidence: medium
key_metric: Peak win rate at 3 parlours used (1.00)
winner_vs_loser_delta: n/a
finding: Players using 3 milking parlour(s) win most often.
implication: Target 3 parlour use per game; more or fewer may not pay off.


## Finding: Best Villes region to contest
source_chart: Chart 13 — Villes region control rate and win correlation
confidence: medium
key_metric: Region green: 0.58 win rate for controllers
winner_vs_loser_delta: n/a
finding: Controlling region green correlates with the highest win rate.
implication: Prioritise placing cheese in region green when competing for Villes control.


## Finding: Fruit balance and winning
source_chart: Chart 14 — Fruit balance scatter (fruited vs jam, by outcome)
confidence: medium
key_metric: Winner imbalance 0.16; Loser imbalance 0.24
winner_vs_loser_delta: Δ-0.08 imbalance ratio
finding: Winners have lower fruit-spend imbalance than losers.
implication: Balance fruited and jam spending (target imbalance ratio < 0.3) to maximise score_fruit.

