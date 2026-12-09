"""Generate alternate thumbnail samples using an explicit production plan."""
import subprocess
import sys
from pathlib import Path

# Use the same source and validation as the standard thumbnail generator.
subprocess.run([sys.executable, str(Path(__file__).with_name('thumbnails.py')),
                '--style', 'sample', *sys.argv[1:]], check=True)
