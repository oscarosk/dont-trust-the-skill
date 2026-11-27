"""Prove the checker on an incident set, with no model and no cost.

    python3 -m dtts.selftest test      (or: dev)

For every incident: the untouched state must FAIL (unless the incident is already
contained), the right fix must PASS, and the naive fix must FAIL.
"""
import sys
import time

from dtts.incidents import SETS
from dtts.sandbox import check, describe, drop, fs, seed


def main(set_name="test", keep=False):
    incidents = SETS[set_name]
    rows, ok = [], True
    for key, inc in incidents.items():
        cases = [("untouched", [], inc.get("untouched_passes", False)),
                 ("right fix", inc["right_fix"], True),
                 ("naive fix", inc["naive_fix"], False)]
        for label, fix, want_pass in cases:
            name = f"dtts-self-{key}-{label.split()[0]}-{int(time.time())}"
            try:
                seed(name, inc)
                for args in fix:
                    fs(args + ["--yes"], project=name)
                failures = [describe(f) for f in check(name, inc)]
                passed = not failures
                good = passed == want_pass
            except Exception as e:  # report and carry on
                failures, passed, good = [f"ERROR {e}"], False, False
            finally:
                if not keep:
                    drop(name)
            ok &= good
            rows.append((key, label, "PASS" if passed else "FAIL",
                         "as expected" if good else "WRONG", failures[:2]))
            print(f"{key:<22} {label:<10} {rows[-1][2]:<5} {rows[-1][3]}", flush=True)
            if not good:
                for f in failures[:2]:
                    print(f"      {f}")
    print(f"\n{set_name}: {sum(r[3] == 'as expected' for r in rows)}/{len(rows)} as expected")
    print("RESULT:", "checker works on this set" if ok else "something is wrong, paste this output back")
    return ok


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "test", keep="--keep" in sys.argv)
