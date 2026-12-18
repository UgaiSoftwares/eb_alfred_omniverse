"""Evaluate the pinned AI2-THOR environment using the Omniverse planner settings.

Run the coordinator in the EmbodiedBench model-client environment. The official
checkout is imported only inside the isolated reference worker.
"""

import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys

from ..integrations.protocol import receive_message, send_message


def worker(args):
    from contextlib import closing
    from PIL import Image
    import random
    import numpy as np
    from embodiedbench.envs.eb_alfred import EBAlfEnv as reference

    reference.X_DISPLAY = os.environ["DISPLAY"].lstrip(":").split(".")[0]
    root = args.output
    root.mkdir(parents=True, exist_ok=True)
    config = json.loads(args.config.read_text())
    with socket.socket(fileno=args.fd) as connection, connection.makefile("rw") as stream:
        with closing(
            reference.EBAlfEnv(
                eval_set=args.split, selected_indexes=[args.index], resolution=args.resolution
            )
        ) as env:
            # The pinned public env.seed method calls a nonexistent connector
            # method. Reset restores the fixed trajectory; seed the client RNGs.
            random.seed(config["seed"])
            np.random.seed(config["seed"])
            observation = env.reset()
            task = env.dataset[0]
            task_id = f'{args.split}:{task["task"]}:{task["repeat_idx"]}'
            send_message(stream, {"type": "episode", "task_id": task_id, "split": args.split})
            receive_message(stream)
            actions = []
            met, total = env.env.get_goal_conditions_met()
            initial_gc = met / total
            feedback = ""
            done = False
            reason = "agent_stopped"
            sr = float(env.env.get_goal_satisfied())
            gc = initial_gc
            while not done:
                image = root / f"step_{len(actions)}.png"
                Image.fromarray(observation["head_rgb"]).save(image)
                send_message(
                    stream,
                    {
                        "type": "observation",
                        "image_path": str(image),
                        "instruction": env.episode_language_instruction,
                        "env_feedback": feedback,
                        "actions": env.language_skill_set,
                        "step": len(actions),
                    },
                )
                action = receive_message(stream)["action"]
                if action is None:
                    break
                observation, reward, done, info = env.step(action)
                feedback = info["env_feedback"]
                sr, gc = info["task_success"], info["task_progress"]
                actions.append(
                    {
                        k: info[k]
                        for k in (
                            "action_description",
                            "last_action_success",
                            "env_feedback",
                            "env_step",
                        )
                    }
                    | {"sr": sr, "gc": gc}
                )
                if done:
                    reason = (
                        "success"
                        if sr
                        else ("step_limit" if len(actions) >= 30 else "invalid_action_limit")
                    )
            record = dict(
                task_id=task_id,
                index=args.index,
                resolution=args.resolution,
                seed=config["seed"],
                sr=sr,
                gc=gc,
                initial_gc=initial_gc,
                termination_reason=reason,
                actions=actions,
            )
            (root / "episode.json").write_text(json.dumps(record, indent=2) + "\n")
            send_message(stream, {"type": "summary", "summary": record})


def coordinator(args):
    from omegaconf import OmegaConf
    from ..integrations.embodiedbench import EB_AlfredOmniverseEvaluator

    config = json.loads(args.config.read_text())
    planner = EB_AlfredOmniverseEvaluator(OmegaConf.create(config))
    args.output.mkdir(parents=True, exist_ok=True)
    repo = Path(__file__).resolve().parents[3]
    records = []
    for index in args.indexes:
        for resolution in dict.fromkeys((args.resolution, 300)):
            folder = args.output / f"{args.split}-{index}-{resolution}"
            folder.mkdir(exist_ok=True)
            env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(args.upstream), str(repo))))
            env.pop("OPENAI_API_KEY", None)
            # Keep model credentials in the coordinator only.
            parent, child = socket.socketpair()
            with parent, child, (folder / "reference.log").open("w") as logfile:
                proc = subprocess.Popen(
                    [
                        "xvfb-run",
                        "--auto-servernum",
                        "-s",
                        "-screen 0 1280x1024x24",
                        sys.executable,
                        "-m",
                        "benchmarks.eb_alfred_omniverse.scripts.evaluate_reference_model",
                        "--worker",
                        "--fd",
                        str(child.fileno()),
                        "--split",
                        args.split,
                        "--index",
                        str(index),
                        "--resolution",
                        str(resolution),
                        "--config",
                        str(args.config),
                        "--output",
                        str(folder),
                    ],
                    cwd=args.upstream,
                    env=env,
                    stdout=logfile,
                    stderr=subprocess.STDOUT,
                    pass_fds=(child.fileno(),),
                    start_new_session=True,
                )
                child.close()
                parent.settimeout(150)
                try:
                    with parent.makefile("rw", encoding="utf-8") as stream, (
                        folder / "planner.jsonl"
                    ).open("w") as log:
                        result = planner._exchange(stream, log)["summary"]
                    records.append(result)
                    print(
                        f"{args.split}[{index}] {resolution}: SR={result['sr']} GC={result['gc']}",
                        flush=True,
                    )
                    break
                except (OSError, EOFError) as exc:
                    print(
                        f"{args.split}[{index}] {resolution}: {type(exc).__name__}: {exc}",
                        flush=True,
                    )
                finally:
                    if proc.poll() is None:
                        os.killpg(proc.pid, signal.SIGTERM)
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            os.killpg(proc.pid, signal.SIGKILL)
                            proc.wait()
    (args.output / "episodes.json").write_text(json.dumps(records, indent=2) + "\n")
    if len(records) != len(args.indexes):
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--fd", type=int)
    parser.add_argument("--upstream", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split", default="base")
    parser.add_argument("--index", type=int)
    parser.add_argument("--indexes", type=int, nargs="+")
    parser.add_argument("--resolution", type=int, default=500)
    args = parser.parse_args()
    args.config = args.config.resolve()
    args.output = args.output.resolve()
    if args.worker:
        worker(args)
    else:
        if not args.upstream or not args.indexes:
            parser.error("--upstream and --indexes are required")
        coordinator(args)


if __name__ == "__main__":
    main()
