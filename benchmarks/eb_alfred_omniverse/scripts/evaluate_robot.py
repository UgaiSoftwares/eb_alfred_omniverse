"""Run the separate fixed-base PhysX robot evaluation in Isaac Sim 5.1."""

import argparse
from collections import Counter
import json
from pathlib import Path
import traceback

from ..robotics.workcell import CASES, FrankaWorkcell


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--robot-usd", help="Franka Panda USD path or URL; defaults to the Isaac Sim asset library")
    parser.add_argument("--gpu", type=int, default=2)
    parser.add_argument("--case", action="append", choices=CASES, help="Case to execute; repeatable")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--save-rgb", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")

    from isaacsim import SimulationApp

    app = SimulationApp({"headless": True, "active_gpu": args.gpu, "physics_gpu": args.gpu, "multi_gpu": False})
    try:
        from isaacsim.core.version import get_version
        from isaacsim.storage.native import get_assets_root_path

        robot_usd = args.robot_usd
        if not robot_usd:
            root = get_assets_root_path()
            if not root:
                raise RuntimeError("Isaac Sim asset root unavailable; provide --robot-usd")
            robot_usd = f"{root}/Isaac/Robots/FrankaRobotics/FrankaPanda/franka.usd"
        args.output.mkdir(parents=True, exist_ok=True)
        workcell = FrankaWorkcell(robot_usd, render=args.save_rgb)
        rows = []
        with (args.output / "robot-episodes.jsonl").open("w", encoding="utf-8") as output:
            for repeat in range(args.repeat):
                for label in args.case or CASES:
                    row = workcell.run(CASES[label])
                    row.update(case=label, trial=repeat, robot_asset=robot_usd, isaac_sim=list(get_version()), gpu=args.gpu)
                    rows.append(row)
                    output.write(json.dumps(row) + "\n")
                    output.flush()
                    if args.save_rgb:
                        from PIL import Image

                        frame = workcell.rgb()
                        if frame is None or frame.size == 0:
                            raise RuntimeError(f"No rendered observation for {label}")
                        Image.fromarray(frame).save(args.output / f"{label}-{repeat}.png")
        nominal = [row for row in rows if row["expected_failure"] is None]
        summary = {
            "track": "physical_robot",
            "episodes": len(rows),
            "nominal_episodes": len(nominal),
            "robot_success_rate": sum(row["robot_task_success"] for row in nominal) / len(nominal) if nominal else None,
            "failure_counts": dict(Counter(row["failure"] for row in rows if row["failure"])),
            "unexpected_outcomes": sum(
                row["failure"] != row["expected_failure"]
                or (row["expected_failure"] is None and not row["robot_task_success"])
                for row in rows
            ),
        }
        (args.output / "robot-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        print(json.dumps(summary, indent=2), flush=True)
        return int(summary["unexpected_outcomes"] > 0)
    except Exception:
        traceback.print_exc()
        return 1
    finally:
        app.close()


if __name__ == "__main__":
    raise SystemExit(main())
