"""Send a few events so a brand-new Cloud warehouse has something to process.
Usage: python3 seed_events.py aa_convert 5"""
import os
import sys

from flagsmith import Flagsmith

event = sys.argv[1] if len(sys.argv) > 1 else "aa_convert"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
fs = Flagsmith(environment_key=os.environ["FS_CLOUD_ENV_KEY"], enable_events=True)
for i in range(n):
    fs.track_event(event, identifier=f"seed-{i}")
fs.flush_events()
fs.close(timeout_seconds=30)
print(f"sent {n} '{event}' events")
