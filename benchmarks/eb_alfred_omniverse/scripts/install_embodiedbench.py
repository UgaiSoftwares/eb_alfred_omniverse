"""Register the Omniverse evaluator in a local EmbodiedBench checkout."""

import argparse
import json
from pathlib import Path


def install(checkout, repo, splits_file, data_root, isaac_python, prompt_root, asset_roots=None):
    package = checkout / "embodiedbench"
    main = package / "main.py"
    source = main.read_text(encoding="utf-8")
    for anchor, entry in (
        ('    "eb-alf": "EB_AlfredEvaluator",', '    "eb-alf-omniverse": "EB_AlfredOmniverseEvaluator",'),
        ('    "eb-alf": "eb_alfred_evaluator",', '    "eb-alf-omniverse": "eb_alfred_omniverse_evaluator",'),
    ):
        if entry not in source:
            if source.count(anchor) != 1:
                raise ValueError(f"Unsupported main.py registry: {anchor}")
            source = source.replace(anchor, anchor + "\n" + entry)
    shim = (
        '"""Omniverse evaluator registered by install_embodiedbench."""\n'
        'import os\nimport sys\n\n'
        f'sys.path.insert(0, os.environ.get("EB_OMNIVERSE_ROOT", {str(repo)!r}))\n'
        'from benchmarks.eb_alfred_omniverse.integrations.embodiedbench import EB_AlfredOmniverseEvaluator\n'
    )
    config = {
        "model_name": "gpt-5.6-luna", "model_type": "remote", "down_sample_ratio": 1,
        "language_only": False, "eval_sets": [], "chat_history": False, "n_shots": 10,
        "detection_box": False, "multistep": 0, "resolution": 500, "exp_name": "baseline",
        "env_feedback": True, "tp": 1, "gpu": 2, "seed": 0, "selected_indexes": [],
        "output": None, "splits_file": str(splits_file), "data_root": str(data_root),
        "isaac_python": str(isaac_python), "prompt_root": str(prompt_root),
    }
    config.update(asset_roots or {})
    files = {
        package / "evaluator/eb_alfred_omniverse_evaluator.py": shim,
        package / "configs/eb-alf-omniverse.yaml": json.dumps(config, indent=2) + "\n",
    }
    for path, content in files.items():
        if path.exists() and path.read_text(encoding="utf-8") != content:
            raise ValueError(f"Conflicting existing file: {path}")
    for path, content in files.items():
        if not path.exists():
            path.write_text(content, encoding="utf-8")
    if main.read_text(encoding="utf-8") != source:
        main.write_text(source, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("checkout", "splits-file", "data-root", "isaac-python", "prompt-root"):
        parser.add_argument("--" + name, required=True, type=Path)
    for name in ("simready-root", "simready-central-root", "residential-root"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    paths = [args.checkout, args.splits_file, args.data_root, args.isaac_python, args.prompt_root]
    paths = [path.expanduser().resolve(strict=True) for path in paths]
    asset_roots = {key: str(path.expanduser().resolve(strict=True))
                   for key in ("simready_root", "simready_central_root", "residential_root")
                   if (path := getattr(args, key)) is not None}
    install(paths[0], Path(__file__).resolve().parents[3], *paths[1:], asset_roots=asset_roots)
    print(f"Registered env=eb-alf-omniverse in {paths[0]}")


if __name__ == "__main__":
    main()
