"""Synthesize one Shorts ending line with the approved voice."""
import argparse
import subprocess
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--text", required=True, help="Complete line to synthesize")
parser.add_argument("--output", type=Path, required=True, help="Output WAV")
parser.add_argument("--position", default="ending", choices=("ending",), help="Use the approved ending timing")
args = parser.parse_args()
if not args.text.strip():
    parser.error("--text must not be blank")

root = Path(__file__).resolve().parents[1]
python = root / "tools/supertonic-env/Scripts/python.exe"
if not python.is_file():
    parser.error("Set up Take E using .agents/skills/bodycam-narration/SKILL.md")
raise SystemExit(subprocess.call([str(python), str(root / "scripts/narrate_take_e.py"),
                                  "--text", args.text, "--output", str(args.output)]))
