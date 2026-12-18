"""EmbodiedBench evaluator adapter (runs in the EmbodiedBench Python environment)."""

from collections import deque
import json
import os
from pathlib import Path
import runpy
import signal
import socket
import subprocess
import tempfile

from .protocol import receive_message, send_message

SUBSETS = ("base", "common_sense", "complex_instruction", "spatial",
           "visual_appearance", "long_horizon")


class EB_AlfredOmniverseEvaluator:
    def __init__(self, config):
        from omegaconf import OmegaConf

        self.config = OmegaConf.to_container(config, resolve=True)

    def check_config_valid(self):
        cfg = self.config
        if cfg["model_type"] != "remote" or not cfg["model_name"].startswith("gpt-"):
            raise ValueError("This integration supports remote GPT models")
        if not os.environ.get("OPENAI_API_KEY"):
            raise ValueError("Set OPENAI_API_KEY in the EmbodiedBench environment")
        if cfg.get("detection_box") or cfg.get("multiview") or cfg.get("visual_icl"):
            raise ValueError("Omniverse supports single-view RGB or language-only evaluation")
        if cfg.get("resident_body_type") is not None:
            raise ValueError("Resident-specific tasks are unavailable in the official Omniverse suite")
        if not 0 < cfg["down_sample_ratio"] <= 1:
            raise ValueError("down_sample_ratio must be in (0, 1]")
        splits = cfg["eval_sets"]
        if len(set(splits)) != len(splits) or set(splits) - set(SUBSETS):
            raise ValueError(f"Choose unique eval_sets from {SUBSETS}")
        indexes = cfg["selected_indexes"]
        if len(set(indexes)) != len(indexes) or any(type(i) is not int or not 0 <= i < 50 for i in indexes):
            raise ValueError("selected_indexes must contain unique indexes from 0 to 49")
        if not 0 <= cfg["n_shots"] <= 10 or cfg["resolution"] < 1 or cfg["gpu"] < 0:
            raise ValueError("Invalid n_shots, resolution or gpu")
        if cfg["multistep"] < 0 or (cfg["chat_history"] and cfg["multistep"]):
            raise ValueError("Use multistep >= 0 without chat_history")
        for key in ("splits_file", "data_root", "isaac_python", "prompt_root"):
            path = Path(cfg[key]).expanduser().resolve()
            if not path.exists():
                raise ValueError(f"{key} does not exist: {path}")
            cfg[key] = str(path)
        for key in ("simready_root", "simready_central_root", "residential_root"):
            cfg[key] = cfg.get(key) or os.environ.get("EB_ALFRED_" + key.upper())
            if cfg.get(key):
                cfg[key] = str(Path(cfg[key]).expanduser().resolve())

    def _make_planner(self, split):
        from embodiedbench.planner.vlm_planner import VLMPlanner

        cfg = self.config
        prompt_root = Path(cfg["prompt_root"])
        prompt = runpy.run_path(str(prompt_root / "system_prompts.py"))["alfred_system_prompt"]
        examples_file = "alfred_long_horizon_examples.json" if split == "long_horizon" else "alfred_examples.json"
        examples = json.loads((prompt_root / examples_file).read_text(encoding="utf-8"))
        planner = VLMPlanner(
            cfg["model_name"], cfg["model_type"], [], prompt, examples,
            n_shot=cfg["n_shots"], chat_history=cfg["chat_history"],
            language_only=cfg["language_only"], use_feedback=cfg["env_feedback"],
            multistep=cfg["multistep"], tp=cfg["tp"], kwargs={},
        )
        planner.reset()
        return planner

    def _exchange(self, stream, log):
        pending = deque()
        planner = None
        previous = None
        task_id = None
        while True:
            message = receive_message(stream)
            kind = message["type"]
            if kind == "summary":
                return message
            if kind == "episode":
                task_id = message["task_id"]
                planner = self._make_planner(message["split"])
                pending.clear()
                previous = None
                send_message(stream, {"ready": True})
                continue
            if kind != "observation" or planner is None:
                raise RuntimeError(f"Unexpected worker message: {kind}")
            planner.set_actions(message["actions"])
            if previous is not None and 0 <= previous < len(message["actions"]):
                planner.update_info({"action_id": previous, "env_feedback": message["env_feedback"]})
            if message["env_feedback"].startswith("Last action is invalid"):
                pending.clear()
            if not pending:
                plan, raw = planner.act(message["image_path"] or "", message["instruction"])
                log.write(json.dumps({"task_id": task_id, "step": message["step"],
                                      "plan": plan, "response": raw,
                                      "usage": getattr(planner.model, "last_usage", None)},
                                     ensure_ascii=False) + "\n")
                log.flush()
                pending.extend(plan if isinstance(plan, list) else [plan])
            action = pending.popleft() if pending else -2
            previous = None if action == -2 else action
            send_message(stream, {"action": previous})

    def evaluate_main(self):
        cfg = self.config
        repo = Path(__file__).resolve().parents[3]
        if cfg.get("output"):
            root = Path(cfg["output"]).expanduser().resolve()
            root.mkdir(parents=True, exist_ok=True)
            if any(root.iterdir()):
                raise ValueError(f"Output directory must be empty: {root}")
        else:
            parent = repo / "benchmarks/eb_alfred_omniverse/results/embodiedbench"
            parent.mkdir(parents=True, exist_ok=True)
            root = Path(tempfile.mkdtemp(prefix="run-", dir=parent))
        cfg["output"] = str(root)
        config_path = root / "config.json"
        config_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        print(f"Omniverse evaluation output: {root}", flush=True)
        env = os.environ.copy()
        env.pop("CUDA_VISIBLE_DEVICES", None)
        env.pop("OPENAI_API_KEY", None)
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(repo), env.get("PYTHONPATH"))))
        parent_sock, child_sock = socket.socketpair()
        with parent_sock, child_sock, (root / "isaac.log").open("w") as isaac_log:
            process = subprocess.Popen(
                [cfg["isaac_python"], "-m", "benchmarks.eb_alfred_omniverse.scripts.embodiedbench_worker",
                 "--fd", str(child_sock.fileno()), "--config", str(config_path)],
                cwd=repo, env=env, stdout=isaac_log, stderr=subprocess.STDOUT,
                pass_fds=(child_sock.fileno(),), start_new_session=True,
            )
            child_sock.close()
            try:
                with parent_sock.makefile("rw", encoding="utf-8") as stream, (root / "planner.jsonl").open("w") as log:
                    result = self._exchange(stream, log)
                if process.wait(timeout=60) or result["exceptions"]:
                    raise RuntimeError(f"Omniverse evaluation failed; see {root}")
                print(json.dumps(result["summary"], indent=2), flush=True)
            except EOFError as exc:
                raise RuntimeError(f"Isaac worker disconnected; see {root / 'isaac.log'}") from exc
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
