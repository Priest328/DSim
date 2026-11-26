"""Small test policy; deterministic mode cycles through allowed actions."""
import random


class RandomPolicy:
    def __init__(self, deterministic: bool = False, seed: int = 25):
        self.deterministic = deterministic
        self.rng = random.Random(seed)

    def choose(self, allowed: list[int], step_index: int) -> int:
        return allowed[step_index % len(allowed)] if self.deterministic else self.rng.choice(allowed)
