"""Run from any working directory: python scripts/run_pipeline.py --build."""
import sys
from pathlib import Path

project = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project / "src"))

from football_report_analyst.workflow import main


if __name__ == "__main__":
    main(["--project", str(project), *sys.argv[1:]])
