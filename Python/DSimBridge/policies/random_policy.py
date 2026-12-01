"""Small test policy; deterministic mode cycles through allowed actions."""
import random


class RandomPolicy:
    def __init__(self, deterministic: bool = False, seed: int = 25):
        self.deterministic = deterministic
        self.rng = random.Random(seed)
        self.transitions: list[dict] = []
        self.episode_ends: list[dict] = []

    def begin_episode(self, episode: tuple[int, int, int]) -> None:
        self.transitions.clear()

    def on_transition(self, message: dict) -> None:
        self.transitions.append(message)

    def end_episode(self, message: dict) -> None:
        self.episode_ends.append(message)

    def choose(self, allowed: list[int], step_index: int) -> int:
        return allowed[step_index % len(allowed)] if self.deterministic else self.rng.choice(allowed)
