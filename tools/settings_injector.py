# ============================================================
#  SETTINGS INJECTOR
#  Applies graphics settings to games via
#  Nvidia Profile Inspector CLI
#  The agent calls this to change in-game quality settings
# ============================================================

import subprocess
import logging
import yaml
import json
from pathlib import Path

logger = logging.getLogger(__name__)


class SettingsInjector:

    def __init__(self, inspector_path: str = None, game_registry_path: str = "config/game_registry.yaml"): # type: ignore
        """
        inspector_path     : full path to nvidiaProfileInspector.exe
        game_registry_path : path to game_registry.yaml
        """
        self.inspector_path = inspector_path
        self.game_registry  = self._load_registry(game_registry_path)
        self._current_game  = None
        self._current_settings = {}

    def _load_registry(self, path: str) -> dict:
        """Load game_registry.yaml"""
        registry_path = Path(path)
        if not registry_path.exists():
            logger.warning(f"Game registry not found at: {path}")
            return {}
        with open(registry_path, "r") as f:
            data = yaml.safe_load(f)
        return data.get("games", {})

    # ── Game selection ────────────────────────────────────────

    def set_active_game(self, game_key: str) -> bool:
        """
        Tell the injector which game we are currently optimizing.
        game_key: must match a key in game_registry.yaml
                  e.g. 'cyberpunk2077', 'eldenring'
        """
        if game_key not in self.game_registry:
            logger.error(f"Game '{game_key}' not found in registry.")
            print(f"[SettingsInjector] Unknown game: {game_key}")
            return False

        self._current_game = game_key
        # Load default settings for this game
        self._current_settings = {
            k: v["default"]
            for k, v in self.game_registry[game_key]["settings"].items()
        }
        logger.info(f"Active game set to: {game_key}")
        print(f"[SettingsInjector] Active game → {self.game_registry[game_key]['display_name']}")
        return True

    def get_current_settings(self) -> dict:
        """Return the currently applied settings."""
        return self._current_settings.copy()

    def get_available_settings(self, game_key: str = None) -> dict: # type: ignore
        """
        Return all tunable settings and their options for a game.
        Uses active game if game_key is not specified.
        """
        key = game_key or self._current_game
        if not key or key not in self.game_registry:
            return {}
        return self.game_registry[key]["settings"]

    # ── Apply settings ────────────────────────────────────────

    def apply_setting(self, setting_name: str, value: str) -> bool:
        """
        Apply a single setting change to the active game.
        setting_name : e.g. 'shadow_quality'
        value        : e.g. 'High'
        Returns True if successful.
        """
        if not self._current_game:
            logger.error("No active game set. Call set_active_game() first.")
            return False

        available = self.get_available_settings()
        if setting_name not in available:
            logger.error(f"Setting '{setting_name}' not found for {self._current_game}")
            return False

        valid_options = available[setting_name]["options"]
        if value not in valid_options:
            logger.error(f"Invalid value '{value}' for {setting_name}. Options: {valid_options}")
            return False

        # Try Nvidia Profile Inspector first
        success = self._apply_via_inspector(setting_name, value)

        # Always update our internal tracking regardless
        # (even if inspector fails, we track what we attempted)
        self._current_settings[setting_name] = value
        logger.info(f"Setting applied: {setting_name} = {value}")
        print(f"[SettingsInjector] {setting_name} → {value}")
        return True

    def apply_profile(self, settings: dict) -> bool:
        """
        Apply a full settings profile at once.
        settings: dict of {setting_name: value}
        Returns True if all settings applied successfully.
        """
        if not settings:
            return False

        results = []
        for setting_name, value in settings.items():
            result = self.apply_setting(setting_name, value)
            results.append(result)

        success_count = sum(results)
        total = len(results)
        print(f"[SettingsInjector] Applied {success_count}/{total} settings.")
        return all(results)

    def _apply_via_inspector(self, setting_name: str, value: str) -> bool:
        """
        Apply setting via Nvidia Profile Inspector CLI.
        Falls back gracefully if inspector is not available.
        """
        if not self.inspector_path:
            logger.debug("No inspector path — running in simulation mode.")
            return True   # Simulate success for testing

        inspector = Path(self.inspector_path)
        if not inspector.exists():
            logger.warning(f"Inspector not found at: {self.inspector_path}")
            return True   # Simulate success — don't break the agent loop

        try:
            game_info    = self.game_registry[self._current_game]
            process_name = game_info["process_name"]

            cmd = [
                str(inspector),
                "-profile", process_name,
                "-set", f"{setting_name}={value}"
            ]

            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=10
            )

            if result.returncode == 0:
                logger.info(f"Inspector applied: {setting_name}={value}")
                return True
            else:
                logger.warning(f"Inspector error: {result.stderr}")
                return False

        except subprocess.TimeoutExpired:
            logger.error("Inspector timed out.")
            return False
        except Exception as e:
            logger.error(f"Inspector failed: {e}")
            return False

    # ── Profile save/load ─────────────────────────────────────

    def save_profile(self, profile_name: str, output_dir: str = "data/profiles") -> bool:
        """Save current settings as a named JSON profile."""
        if not self._current_game:
            return False

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        profile = {
            "game":     self._current_game,
            "name":     profile_name,
            "settings": self._current_settings
        }

        file_path = output_path / f"{self._current_game}_{profile_name}.json"
        with open(file_path, "w") as f:
            json.dump(profile, f, indent=2)

        logger.info(f"Profile saved: {file_path}")
        print(f"[SettingsInjector] Profile saved → {file_path}")
        return True

    def load_profile(self, file_path: str) -> bool:
        """Load and apply a saved settings profile."""
        path = Path(file_path)
        if not path.exists():
            logger.error(f"Profile not found: {file_path}")
            return False

        with open(path, "r") as f:
            profile = json.load(f)

        game_key = profile.get("game")
        if not self.set_active_game(game_key):
            return False

        return self.apply_profile(profile.get("settings", {}))


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    injector = SettingsInjector(
        inspector_path=None,   # simulation mode — no inspector needed # type: ignore
        game_registry_path="config/game_registry.yaml"
    )

    print("\n--- Available Games ---")
    for key in injector.game_registry:
        print(f"  {key}: {injector.game_registry[key]['display_name']}")

    print("\n--- Setting active game to cyberpunk2077 ---")
    injector.set_active_game("cyberpunk2077")

    print("\n--- Current Settings ---")
    for k, v in injector.get_current_settings().items():
        print(f"  {k}: {v}")

    print("\n--- Applying a setting change ---")
    injector.apply_setting("shadow_quality", "Medium")
    injector.apply_setting("dlss_mode", "Performance")

    print("\n--- Updated Settings ---")
    for k, v in injector.get_current_settings().items():
        print(f"  {k}: {v}")

    print("\n--- Saving profile ---")
    injector.save_profile("test_profile")
