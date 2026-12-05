"""Pick the 12 registered mutants from mutants-all.json (litmus's full list).

Strata, fixed before any run: all 3 file-level mutants, then a seeded
random sample per line-level operator. Seed 20261205.
Usage: python3 select_mutants.py mutants-all.json mutants.json
"""
import json
import random
import sys

QUOTA = {"delete-body": None, "truncate": None, "drop-description": None,
         "delete-instruction": 3, "invert-rule": 2, "wrong-fact": 2, "swap-tool-names": 2}

doc = json.load(open(sys.argv[1], encoding="utf-8"))
rng = random.Random(20261205)
picked = []
for op, k in QUOTA.items():
    pool = sorted((m for m in doc["mutants"] if m["operator"] == op), key=lambda m: m["id"])
    picked += pool if k is None else rng.sample(pool, k)
doc["mutants"] = picked
json.dump(doc, open(sys.argv[2], "w", encoding="utf-8"), indent=2)
for m in picked:
    print(m["id"], "|", m["description"][:110])
