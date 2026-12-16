"""EB-ALFRED action indexing and text parsing."""

import json
import re
from pathlib import Path


CATEGORIES = json.loads(
    (Path(__file__).parents[1] / "configs/action_categories.json").read_text()
)
PUT = "put down the object in hand"
DROP = "drop the object in hand"

GLOBAL_ACTIONS = (
    *(f"find a {name}" for name in CATEGORIES["alfred_objs"]),
    *(f"pick up the {name}" for name in CATEGORIES["alfred_pick_obj"]),
    PUT, DROP,
    *(f"{verb} the {name}" for name in CATEGORIES["alfred_open_obj"]
      for verb in ("open", "close")),
    *(f"turn {mode} the {name}" for name in CATEGORIES["alfred_toggle_obj"]
      for mode in ("on", "off")),
    *(f"slice the {name}" for name in CATEGORIES["alfred_slice_obj"]),
)

PATTERN = re.compile(
    r"(find|pick up|open|close|turn on|turn off|slice) "
    r"(?:(?:a|an|the) )?([a-z][a-z0-9_]*(?: [a-z][a-z0-9_]*)*)"
)


def parse(action, vocabulary):
    if type(action) is int and 0 <= action < len(vocabulary):
        action = vocabulary[action]
    if not isinstance(action, str):
        raise ValueError("instruction not supported")
    text = " ".join(action.lower().split())
    if text in (PUT, DROP):
        return action, text.split()[0], ""
    match = PATTERN.fullmatch(text)
    if not match:
        raise ValueError("instruction not supported")
    verb, name = match.groups()
    return action, verb, name.replace(" ", "")
