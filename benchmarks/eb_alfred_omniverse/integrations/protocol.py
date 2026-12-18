"""Private, line-delimited JSON transport between the planner and Isaac process."""

import json


def send_message(stream, message):
    stream.write(json.dumps(message, ensure_ascii=False) + "\n")
    stream.flush()


def receive_message(stream):
    line = stream.readline()
    if not line:
        raise EOFError("Omniverse evaluation connection closed")
    return json.loads(line)
