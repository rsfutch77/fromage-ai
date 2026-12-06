"""Q-learning agent that values each legal move by the state it produces.

For a player about to move from state ``s``, every legal move ``a`` is
simulated to its afterstate ``a' = apply_turn(s, a)`` and scored as

    Q(s, a) = partial_score(a') - partial_score(s) + V(a')

``partial_score`` is the points already banked (``src.game.scoring``) and
``V(a')`` estimates the points the player will still gain before the game
ends. ``V`` is linear, ``w . encode_state(a') + b``, or a two hidden layer
numpy network over the same input. The move's position in the legal list
is not an input, so moves are told apart by what they do.

``partial_score(s)`` is the same for every move from ``s`` and is dropped when
choosing.

Moves are simulated on ``preview_state(s)``, a copy whose order card deck is
reordered by the agent's generator, so a move that draws order cards is
valued on cards the player could expect, not on the ones the deck will
deal (14.1.9). The chosen move is then applied to the real state.

With ``reward_mode: "margin"`` every score above is replaced by the player's
margin over the opponents: own points minus the mean of the opponents'
(``margin_reference: "mean"``) or minus the best opponent's (``"best"``).
``V`` then estimates the margin still to be gained. See requirements
sections 10, 14.1 and 14.4.
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from src.ai.agent import Agent
from src.ai.hidden_info import preview_state
from src.ai.state_encoder import STATE_VECTOR_SIZE, _BASE_SIZE, encode_state
from src.game.actions import TurnAction, all_legal_turn_actions
from src.game.engine import apply_turn
from src.game.scoring import partial_scores

if TYPE_CHECKING:
    from src.game.data_loader import GameDataLoader
    from src.game.scoring import ScoreBreakdown
    from src.game.state import GameState

ACTION_ENCODING: str = "afterstate"
REWARD_MODES: tuple[str, ...] = ("score", "margin")
MARGIN_REFERENCES: tuple[str, ...] = ("mean", "best")
_HIDDEN: int = 64
_DEFAULT_TD_CLIP: float = 10.0
_TIE_TOLERANCE: float = 1e-9


class LegacyModelError(ValueError):
    """Raised when loading a model saved before the afterstate encoding."""


def margin(points: list[float], player_id: int, reference: str) -> float:
    """``points[player_id]`` minus the mean or the best of the other entries."""
    others = [p for i, p in enumerate(points) if i != player_id]
    ref = max(others) if reference == "best" else sum(others) / len(others)
    return points[player_id] - ref


def _choice(config: dict, key: str, allowed: tuple[str, ...], default: str) -> str:
    value = str(config.get(key, default))
    if value not in allowed:
        raise ValueError(f"{key} must be one of {allowed}, got {value!r}")
    return value


@dataclass
class Decision:
    """One move choice, kept for the TD update after the game.

    ``features`` holds one afterstate encoding per legal move and
    ``partials`` the partial score of each afterstate. ``pre_partial`` is the
    partial score of the state the player moved from.
    """
    features: np.ndarray
    partials: np.ndarray
    pre_partial: float
    chosen: int

    @property
    def chosen_features(self) -> np.ndarray:
        return self.features[self.chosen]

    @property
    def chosen_partial(self) -> float:
        return float(self.partials[self.chosen])


class QAgent(Agent):
    """Epsilon-greedy over afterstate values, learned by TD(0).

    *config* keys: epsilon_start, alpha, gamma, weight_decay, td_clip,
    max_step_norm, use_network_approx, use_enhanced_encoder, reward_mode,
    margin_reference. ``value_target`` is read by the training loop
    (``src.ai.training``).
    """

    def __init__(
        self,
        data: GameDataLoader,
        config: dict,
        seed: int | None = None,
    ) -> None:
        self._data = data
        self._config = config
        self._rng = random.Random(seed)
        self._np_rng = np.random.default_rng(seed)
        self._epsilon: float = float(config.get("epsilon_start", 1.0))
        self._alpha: float = float(config.get("alpha", 0.001))
        self._gamma: float = float(config.get("gamma", 1.0))
        self._use_network: bool = bool(config.get("use_network_approx", False))
        self._weight_decay: float = float(config.get("weight_decay", 1e-6))
        self._td_clip: float = float(config.get("td_clip", _DEFAULT_TD_CLIP))
        max_step = config.get("max_step_norm")
        self._max_step_norm: float | None = None if max_step is None else float(max_step)
        self._reward_mode: str = _choice(config, "reward_mode", REWARD_MODES, "score")
        self._margin_reference: str = _choice(config, "margin_reference", MARGIN_REFERENCES, "mean")
        self._enhanced_encoder: bool = bool(config.get("use_enhanced_encoder", True))
        self._state_size: int = STATE_VECTOR_SIZE if self._enhanced_encoder else _BASE_SIZE

        if self._use_network:
            scale = 0.01
            self._params: dict[str, np.ndarray] = {
                "W1": self._np_rng.normal(0, scale, (self._state_size, _HIDDEN)),
                "b1": np.zeros(_HIDDEN),
                "W2": self._np_rng.normal(0, scale, (_HIDDEN, _HIDDEN)),
                "b2": np.zeros(_HIDDEN),
                "W3": self._np_rng.normal(0, scale, (_HIDDEN, 1)),
                "b3": np.zeros(1),
            }
        else:
            self._weights: np.ndarray = np.zeros(self._state_size, dtype=np.float64)
            self._bias: float = 0.0

    # ------------------------------------------------------------------
    # Acting
    # ------------------------------------------------------------------

    @property
    def gamma(self) -> float:
        return self._gamma

    def choose_action(self, state: GameState, player_id: int) -> TurnAction:
        """Return a legal TurnAction, epsilon-greedy over afterstate values."""
        action, _after, _decision = self.decide(state, player_id)
        return action

    def decide(
        self, state: GameState, player_id: int,
    ) -> tuple[TurnAction, GameState, Decision]:
        """Choose a move and return ``(action, afterstate, decision)``.

        The afterstate is the real state after the move, so the caller does
        not need to apply it again. The decision carries what the agent saw
        in its preview, which is what the value update needs.
        """
        legal, afters, features, partials = self.preview_moves(state, player_id)
        if self._rng.random() < self._epsilon:
            idx = self._rng.randrange(len(legal))
        else:
            idx = self._best_index(self.move_scores(features, partials))
        decision = Decision(
            features=features,
            partials=partials,
            pre_partial=self.partial(state, player_id),
            chosen=idx,
        )
        return legal[idx], apply_turn(state, player_id, legal[idx], self._data), decision

    def preview_moves(
        self, state: GameState, player_id: int,
    ) -> tuple[list[TurnAction], list[GameState], np.ndarray, np.ndarray]:
        """Simulate every legal move on one ``preview_state`` of *state*.

        Returns ``(legal, afterstates, features, partials)`` where row ``i`` of
        *features* encodes afterstate ``i`` and ``partials[i]`` is its partial
        score. The afterstates are previews: their order card deck is not the
        real one.
        """
        legal = all_legal_turn_actions(state, player_id, self._data) or [TurnAction()]
        view = preview_state(state, self._rng)
        afters = [apply_turn(view, player_id, a, self._data) for a in legal]
        features = np.stack([
            encode_state(a, player_id, self._data, enhanced=self._enhanced_encoder) for a in afters
        ]).astype(np.float64)
        partials = np.array([self.partial(a, player_id) for a in afters], dtype=np.float64)
        return legal, afters, features, partials

    def partial(self, state: GameState, player_id: int) -> float:
        """Banked points now: own partial score, or its margin over the opponents."""
        points = partial_scores(state, self._data)
        if self._reward_mode == "score":
            return float(points[player_id])
        return margin(points, player_id, self._margin_reference)

    def final_value(self, scores: list[ScoreBreakdown], player_id: int) -> float:
        """The game result the value targets aim at, in the same units as :meth:`partial`.

        A player's result is ``total + tokens_placed / 16``: the token count is
        the tiebreaker, scaled to stay below one point.
        """
        results = [0.0] * len(scores)
        for s in scores:
            results[s.player_id] = s.total + s.tokens_placed / 16.0
        if self._reward_mode == "score":
            return results[player_id]
        return margin(results, player_id, self._margin_reference)

    def move_scores(self, features: np.ndarray, partials: np.ndarray) -> np.ndarray:
        """``partial_score(a') + V(a')`` per move: Q up to a per-state constant."""
        return partials + self.values(features)

    def _best_index(self, scores: np.ndarray) -> int:
        """Index of a best-scoring move, ties broken at random (requirement 14.1.7).

        Taking the first maximum would pick by list position whenever values
        tie, which they all do before training.
        """
        best = np.flatnonzero(scores >= scores.max() - _TIE_TOLERANCE)
        return int(best[self._rng.randrange(len(best))])

    # ------------------------------------------------------------------
    # Value function
    # ------------------------------------------------------------------

    def values(self, features: np.ndarray) -> np.ndarray:
        """V for each row of *features* (shape ``(n, state_size)``)."""
        if self._use_network:
            p = self._params
            h1 = np.maximum(0.0, features @ p["W1"] + p["b1"])
            h2 = np.maximum(0.0, h1 @ p["W2"] + p["b2"])
            return (h2 @ p["W3"] + p["b3"])[:, 0]
        return features @ self._weights + self._bias

    @property
    def uses_network(self) -> bool:
        return self._use_network

    def parameters(self) -> dict[str, np.ndarray]:
        """Every learned array, keyed as :meth:`save` writes them."""
        if self._use_network:
            return dict(self._params)
        return {"weights": self._weights, "bias": np.array([self._bias])}

    def first_layer_active(self, features: np.ndarray) -> np.ndarray:
        """Per hidden unit, whether it is active for any row of *features*. Network only."""
        p = self._params
        return np.any(features @ p["W1"] + p["b1"] > 0.0, axis=0)

    def value(self, x: np.ndarray) -> float:
        """V for a single encoded afterstate."""
        return float(self.values(x[np.newaxis, :])[0])

    def update_value(self, x: np.ndarray, target: float) -> float:
        """One TD step moving V(x) towards *target*. Returns the clipped error.

        The error is clipped to ``td_clip``. When ``max_step_norm`` is set, the
        whole parameter step is also scaled down to that L2 norm: the first
        layer's gradient carries factors of W2 and W3, so a clipped error alone
        does not bound the step once those grow (requirement 14.6.1).
        """
        delta = float(np.clip(target - self.value(x), -self._td_clip, self._td_clip))
        if self._use_network:
            params = self._params
            grads = self._network_gradients(x)
        else:
            params = {"weights": self._weights}
            grads = {"weights": x}
        steps = {k: self._alpha * delta * g for k, g in grads.items()}
        # The network's output bias is b3, already in grads; the linear bias is separate.
        bias_step = 0.0 if self._use_network else self._alpha * delta
        if self._max_step_norm is not None:
            # The cap bounds the whole change to the parameters, weight decay included.
            changes = {k: s - self._weight_decay * params[k] for k, s in steps.items()}
            norm = math.sqrt(sum(float(np.sum(c * c)) for c in changes.values()) + bias_step ** 2)
            if norm > self._max_step_norm:
                scale = self._max_step_norm / norm
                for key, change in changes.items():
                    params[key] += change * scale
                if not self._use_network:
                    self._bias += bias_step * scale
                return delta
        for key, step in steps.items():
            params[key] *= (1.0 - self._weight_decay)
            params[key] += step
        if not self._use_network:
            self._bias += bias_step
        return delta

    def _network_gradients(self, x: np.ndarray) -> dict[str, np.ndarray]:
        """Gradient of V(x) with respect to each network parameter."""
        p = self._params
        z1 = x @ p["W1"] + p["b1"]
        h1 = np.maximum(0.0, z1)
        z2 = h1 @ p["W2"] + p["b2"]
        h2 = np.maximum(0.0, z2)

        dz2 = p["W3"][:, 0] * (z2 > 0)
        dz1 = (dz2 @ p["W2"].T) * (z1 > 0)
        return {
            "W3": h2.reshape(-1, 1),
            "b3": np.ones(1),
            "W2": np.outer(h1, dz2),
            "b2": dz2,
            "W1": np.outer(x, dz1),
            "b1": dz1,
        }

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self, path: Path) -> None:
        """Serialise weights and hyperparameters to *path* (.npz)."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        arrays: dict[str, np.ndarray] = {
            "config": np.array([json.dumps(self._config)], dtype=np.str_),
            "epsilon": np.array([self._epsilon], dtype=np.float64),
            "action_encoding": np.array([ACTION_ENCODING], dtype=np.str_),
        }
        if self._use_network:
            arrays.update(self._params)
        else:
            arrays["weights"] = self._weights
            arrays["bias"] = np.array([self._bias], dtype=np.float64)
        np.savez(path, **arrays)

    @classmethod
    def load(cls, path: Path, data: GameDataLoader) -> "QAgent":
        """Deserialise a model saved by :meth:`save`.

        Raises LegacyModelError for models saved before the afterstate
        encoding: their weights index list positions and cannot be reused.
        Files are read without pickle, so loading a model cannot run code.
        A model saved with object arrays raises ValueError; if it is your
        own, ``python tools/resave_models.py PATH`` rewrites it without them.
        """
        path = Path(path)
        npz = np.load(path, allow_pickle=False)
        if "action_encoding" not in npz.files:
            raise LegacyModelError(
                f"{path} predates the afterstate move encoding (requirement 14.1) and must be retrained."
            )
        try:
            encoding = str(npz["action_encoding"][0])
            config = json.loads(str(npz["config"][0]))
        except ValueError as exc:
            raise ValueError(
                f"{path} stores object arrays, which need pickle to load. If you trust the file, "
                "rewrite it with: python tools/resave_models.py PATH"
            ) from exc
        if encoding != ACTION_ENCODING:
            raise LegacyModelError(
                f"{path} predates the afterstate move encoding (requirement 14.1) and must be retrained."
            )
        agent = cls(data=data, config=config)
        agent._epsilon = float(npz["epsilon"][0])
        if agent._use_network:
            agent._params = {k: npz[k] for k in ("W1", "b1", "W2", "b2", "W3", "b3")}
        else:
            agent._weights = npz["weights"]
            agent._bias = float(npz["bias"][0])
        return agent
