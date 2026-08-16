# ============================================================
#  SEARCH SPACE
#  Defines the tunable settings and their valid ranges.
#  Reads from game_registry.yaml and converts settings
#  into a format that Bayesian optimizer can work with.
# ============================================================

import yaml
import logging
import itertools
from pathlib import Path

logger = logging.getLogger(__name__)


class SearchSpace:

    def __init__(self, game_registry_path: str = "config/game_registry.yaml"):
        self.registry = self._load_registry(game_registry_path)
        self._current_game = None
        self._dimensions   = []
        self._setting_names = []

    def _load_registry(self, path: str) -> dict:
        """Load game registry yaml."""
        p = Path(path)
        if not p.exists():
            logger.warning(f"Registry not found: {path}")
            return {}
        with open(p, "r") as f:
            data = yaml.safe_load(f)
        return data.get("games", {})

    def set_game(self, game_key: str) -> bool:
        """
        Set the active game and build the search space dimensions.
        Must be called before suggest() or all_combinations().
        """
        if game_key not in self.registry:
            logger.error(f"Game not found in registry: {game_key}")
            return False

        self._current_game  = game_key
        self._dimensions    = []
        self._setting_names = []

        settings = self.registry[game_key]["settings"]
        for name, info in settings.items():
            self._setting_names.append(name)
            self._dimensions.append(info["options"])

        logger.info(f"Search space set for {game_key}: "
                    f"{len(self._setting_names)} dimensions")
        print(f"[SearchSpace] {game_key}: {len(self._setting_names)} "
              f"tunable settings")
        return True

    def get_dimensions(self) -> list:
        """Return list of option lists for each setting."""
        return self._dimensions

    def get_setting_names(self) -> list:
        """Return list of setting names."""
        return self._setting_names

    def get_defaults(self) -> dict:
        """Return default settings for the active game."""
        if not self._current_game:
            return {}
        settings = self.registry[self._current_game]["settings"]
        return {name: info["default"] for name, info in settings.items()}

    def decode(self, indices: list) -> dict:
        """
        Convert a list of option indices into a settings dict.
        e.g. [0, 1, 2] → {'shadow_quality': 'Low', 'dlss': 'Balanced', ...}
        """
        result = {}
        for i, (name, options) in enumerate(
            zip(self._setting_names, self._dimensions)
        ):
            idx = max(0, min(int(round(indices[i])), len(options) - 1))
            result[name] = options[idx]
        return result

    def encode(self, settings: dict) -> list:
        """
        Convert a settings dict into a list of option indices.
        Reverse of decode().
        """
        indices = []
        for name, options in zip(self._setting_names, self._dimensions):
            value = settings.get(name, options[0])
            idx   = options.index(value) if value in options else 0
            indices.append(idx)
        return indices

    def all_combinations(self) -> list:
        """
        Return all possible setting combinations.
        Only use for small search spaces — grows exponentially!
        """
        if not self._dimensions:
            return []
        all_combos = list(itertools.product(*[
            range(len(opts)) for opts in self._dimensions
        ]))
        return [self.decode(list(c)) for c in all_combos]

    def total_combinations(self) -> int:
        """Return total number of possible combinations."""
        total = 1
        for opts in self._dimensions:
            total *= len(opts)
        return total

    def random_sample(self) -> dict:
        """Return a random valid settings combination."""
        import random
        indices = [random.randint(0, len(opts) - 1)
                   for opts in self._dimensions]
        return self.decode(indices)


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    space = SearchSpace("config/game_registry.yaml")

    print("Setting game to cyberpunk2077...")
    space.set_game("cyberpunk2077")

    print(f"\nTotal combinations: {space.total_combinations()}")
    print(f"Setting names: {space.get_setting_names()}")
    print(f"\nDefaults: {space.get_defaults()}")
    print(f"\nRandom sample: {space.random_sample()}")

    print(f"\nEncoding defaults:")
    defaults = space.get_defaults()
    indices  = space.encode(defaults)
    decoded  = space.decode(indices)
    print(f"  Original:  {defaults}")
    print(f"  Encoded:   {indices}")
    print(f"  Decoded:   {decoded}")
    print(f"  Match: {defaults == decoded}")
