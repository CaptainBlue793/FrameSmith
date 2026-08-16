# ============================================================
#  MAIN — GPU OPTIMIZER ENTRY POINT
#  Run headless agent loop from command line:
#
#  python main.py --game cyberpunk2077
#  python main.py --game eldenring --trials 20
#
#  For the live dashboard run separately:
#  streamlit run dashboard/app.py
# ============================================================

import sys
import argparse
import logging
import warnings
import yaml
from pathlib import Path
from dotenv import load_dotenv

# Suppress deprecation warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

# Load .env file
load_dotenv()

# ── Logging setup ─────────────────────────────────────────────
def setup_logging(level: str = "INFO", log_file: str = None): # type: ignore
    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file))

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers
    )

# ── Argument parser ───────────────────────────────────────────
def parse_args():
    parser = argparse.ArgumentParser(
        description="Agentic GPU Visual Quality + FPS Optimizer"
    )
    parser.add_argument(
        "--game", "-g",
        type=str,
        default="cyberpunk2077",
        help="Game key from game_registry.yaml (default: cyberpunk2077)"
    )
    parser.add_argument(
        "--trials", "-t",
        type=int,
        default=None,
        help="Max trials to run (overrides settings.yaml)"
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default="config/settings.yaml",
        help="Path to settings.yaml (default: config/settings.yaml)"
    )
    parser.add_argument(
        "--list-games",
        action="store_true",
        help="List all available games and exit"
    )
    return parser.parse_args()


# ── List available games ──────────────────────────────────────
def list_games():
    path = Path("config/game_registry.yaml")
    if not path.exists():
        print("game_registry.yaml not found.")
        return
    with open(path, "r") as f:
        data = yaml.safe_load(f)
    games = data.get("games", {})
    print("\nAvailable games:")
    for key, info in games.items():
        print(f"  {key:20} → {info['display_name']}")
    print()


# ── Main ──────────────────────────────────────────────────────
def main():
    args = parse_args()

    if args.list_games:
        list_games()
        return

    # Load config
    config_path = args.config
    if not Path(config_path).exists():
        print(f"Config not found: {config_path}")
        sys.exit(1)

    with open(config_path, "r") as f:
        config = yaml.safe_load(f)

    # Setup logging
    log_cfg = config.get("logging", {})
    setup_logging(
        level=log_cfg.get("level", "INFO"),
        log_file=log_cfg.get("log_file") if log_cfg.get("log_to_file") else None # type: ignore
    )

    logger = logging.getLogger("main")

    # Override trials if specified
    if args.trials:
        config["agent"]["trials_per_session"] = args.trials
        logger.info(f"Trial count overridden to: {args.trials}")

    # ── Banner ────────────────────────────────────────────────
    print("""
    ╔══════════════════════════════════════════════╗
    ║       FRAMESMITH — Agentic GPU Optimizer     ║
    ║       RTX 5070 Ti · Local · Free             ║
    ╚══════════════════════════════════════════════╝
    """)
    print(f"  Game:    {args.game}")
    print(f"  Trials:  {config['agent']['trials_per_session']}")
    print(f"  FPS:     {config['targets']['min_fps']} - "
          f"{config['targets']['target_fps']}")
    print(f"  Model:   {config['llm']['model']} via Ollama")
    print()
    print("  Tip: Run 'streamlit run dashboard/app.py' in another")
    print("       terminal to see the live dashboard.")
    print()

    # ── Start agent ───────────────────────────────────────────
    try:
        from agent.agent_core import AgentCore

        logger.info(f"Starting optimization for: {args.game}")
        agent = AgentCore(config_path=config_path)
        best_score = agent.run(game_key=args.game)

        print(f"\n  Optimization complete!")
        print(f"  Best score: {best_score:.4f}")
        print(f"  Profile saved to: data/profiles/{args.game}_best.json")

    except KeyboardInterrupt:
        print("\n  Stopped by user.")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        print(f"\n  Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
