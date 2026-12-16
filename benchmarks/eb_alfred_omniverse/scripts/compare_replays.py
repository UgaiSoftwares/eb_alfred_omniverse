"""Compare official AI2-THOR replay JSON against Isaac Sim episode logs."""

import argparse
from itertools import zip_longest
import json
from pathlib import Path
import sys


ACTION_FIELDS = ("action_description", "last_action_success", "env_feedback", "sr", "gc")


def episode_key(record):
    return record["split"], record["source_task_id"], record["repeat_idx"]


def compare(reference, episode):
    same_actions = [step["action_description"] for step in reference["actions"]] == [
        step["action_description"] for step in episode["actions"]
    ]
    differences = []
    for index, (source, port) in enumerate(zip_longest(reference["actions"], episode["actions"]), 1):
        source, port = source or {}, port or {}
        fields = {field: {"reference": source.get(field), "port": port.get(field)}
                  for field in ACTION_FIELDS if source.get(field) != port.get(field)}
        if fields:
            differences.append({"step": index, "fields": fields})

    last_reference = reference["actions"][-1] if reference["actions"] else {}
    outcomes = {
        "initial_gc": (reference["initial_gc"], episode["initial_gc"]),
        "sr": (last_reference.get("sr", int(reference["initial_gc"] == 1)), episode["sr"]),
        "gc": (last_reference.get("gc", reference["initial_gc"]), episode["gc"]),
        "termination_reason": (reference["termination_reason"], episode["termination_reason"]),
    }
    return {
        "task_id": episode["task_id"],
        "same_actions": same_actions,
        "outcomes": {key: {"reference": source, "port": port}
                     for key, (source, port) in outcomes.items()},
        "step_differences": differences,
        "port_exception": episode["exception"],
        "matches": (same_actions and not differences and not episode["exception"]
                    and all(source == port for source, port in outcomes.values())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episodes", type=Path, required=True)
    reference_source = parser.add_mutually_exclusive_group(required=True)
    reference_source.add_argument("--reference", type=Path, action="append")
    reference_source.add_argument("--reference-dir", type=Path,
                                  help="Directory of per-episode reference JSON files")
    parser.add_argument("--require-match", action="store_true",
                        help="Require one matching reference for every episode")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    paths = args.reference or sorted(args.reference_dir.glob("*.json"))
    if not paths:
        parser.error(f"No reference JSON files in {args.reference_dir}")

    episodes = {}
    for line in args.episodes.read_text(encoding="utf-8").splitlines():
        episode = json.loads(line)
        key = episode_key(episode)
        if key in episodes:
            parser.error(f"Duplicate Omniverse episode {key}")
        episodes[key] = episode

    comparisons = []
    reference_keys = set()
    for path in paths:
        source = json.loads(path.read_text(encoding="utf-8"))
        key = source["split"], source["task"]["task"], source["task"]["repeat_idx"]
        if key not in episodes:
            parser.error(f"No Omniverse episode for reference file {path}")
        if args.require_match and key in reference_keys:
            parser.error(f"Duplicate reference episode {key}")
        reference_keys.add(key)
        comparisons.append(compare(source, episodes[key]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(comparisons, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    if not args.require_match:
        return 0
    missing = episodes.keys() - reference_keys
    mismatches = sum(not row["matches"] for row in comparisons)
    if missing or mismatches:
        print(f"{len(missing)} missing references, {mismatches} mismatched episodes. See {args.output}.",
              file=sys.stderr)
    return int(bool(missing or mismatches))


if __name__ == "__main__":
    raise SystemExit(main())
