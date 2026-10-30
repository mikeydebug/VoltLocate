"""
Main entry point for running the EV Charging Station Site Selection pipeline.
Usage:
    python main.py
    python main.py --config config/settings.yaml
"""

import sys
from src.pipeline import run_pipeline

if __name__ == "__main__":
    config_file = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "config/settings.yaml"
    run_pipeline(config_file)
