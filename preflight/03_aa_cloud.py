"""Test 3: the A/A loop on Flagsmith Cloud (Kunal's "run the loop once on
something disposable" check).

Both variations are identical, and every identity converts with the same
probability, so Flagsmith SHOULD report an inconclusive result: chance to beat
control near 50%, credible interval across zero, split near 50/50, no sample
ratio mismatch warning. If it reports a winner, our wiring is wrong.

Set up first, in the Cloud dashboard (environment = the one FS_CLOUD_ENV_KEY
belongs to):
  1. Warehouse: Environment settings -> enable the Flagsmith managed warehouse.
  2. Flag `aa_check`, multivariate from the start. Control value "same",
     one variation with key `variant_a` and value "same". Both have keys.
  3. Metric `aa_convert`: Occurrence, direction up.
  4. Experiment on `aa_check`: everyone, 100% of traffic, 50/50, metric aa_convert.
Then:  python3 03_aa_cloud.py            (200 identities, ~2 minutes)
"""
import collections
import os
import random
import sys
import time

from flagsmith import Flagsmith

FLAG = os.environ.get("AA_FLAG", "aa_check")
EVENT = os.environ.get("AA_EVENT", "aa_convert")
N = int(os.environ.get("AA_N", "200"))
P = float(os.environ.get("AA_P", "0.3"))

key = os.environ.get("FS_CLOUD_ENV_KEY")
if not key:
    sys.exit("FS_CLOUD_ENV_KEY is not set")

# Default event queue (1,000). A small queue silently drops the oldest events when
# it fills faster than it sends, so we keep the default and flush regularly.
fs = Flagsmith(environment_key=key, enable_events=True)

run_id = time.strftime("%m%d-%H%M%S")
rng = random.Random(run_id)
served = collections.Counter()
converted = collections.Counter()
not_enrolled = 0

for i in range(N):
    ident = f"aa-{run_id}-{i}"  # stable for this visitor, unique across visitors
    flag = fs.get_experiment_flag(FLAG, identifier=ident)  # records the exposure
    label = getattr(flag, "variant", None) or "<none>"  # DefaultFlag has no variant
    served[label] += 1
    if getattr(flag, "experiment", None) is None:
        not_enrolled += 1
    if rng.random() < P:  # same rate for every variation: that is the point
        fs.track_event(EVENT, identifier=ident)
        converted[label] += 1
    if (i + 1) % 25 == 0:
        fs.flush_events()  # send what is queued and wait for it

fs.flush_events()
fs.close(timeout_seconds=30)  # send anything left before exit

print(f"run {run_id}: {N} identities, conversion probability {P} for every variation")
for label in sorted(served):
    n, c = served[label], converted[label]
    print(f"  {label:<12} served {n:>4}  converted {c:>4}  ({c / n:.0%})")
if not_enrolled:
    print(f"WARNING: {not_enrolled} identities came back without experiment metadata.")
    print("         Is the experiment running, on this environment, at 100% rollout?")
if len(served) < 2:
    print("WARNING: only one variation was served. Check the flag is multivariate and the split is 50/50.")
print("\nNow open the experiment in the Cloud dashboard, click Refresh results (max once per 5 min),")
print("and paste back: exposures per variation, chance to beat control, credible interval, any SRM warning.")
