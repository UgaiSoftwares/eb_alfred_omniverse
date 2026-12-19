"""Fetch the pinned SimReady Central models and their rendering dependencies."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path, PurePosixPath
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.parse import quote
from urllib.request import urlopen

from ..isaac_sim.central_assets import ALTERNATE_MODELS, MODELS, model_path, model_source


HUB = "https://huggingface.co"


def runtime_files(name):
    dataset, revision = model_source(name)
    lamp = name == "desk_lamp"
    package = model_path(name).parent if lamp else name
    url = f"{HUB}/api/datasets/{dataset}/tree/{revision}/{package}?recursive=true&expand=false"
    with urlopen(url, timeout=30) as response:
        entries = json.load(response)
    root = model_path(name).as_posix()
    prefixes = tuple(f"{name}/simready_usd/{folder}/"
                     for folder in ("Textures", "materials", "payloads"))
    if lamp:
        prefixes = (f"{package}/textures/",)
    license_path = f"{name}/.metadata/LICENSE.txt"
    files = {
        entry["path"]: entry["size"] for entry in entries
        if entry["type"] == "file" and (
            entry["path"] in {root, license_path}
            or (entry["path"].startswith(prefixes) and "/.thumbs/" not in entry["path"])
            or (entry["path"].startswith(f"{name}/simready_usd/source_assets/")
                and entry["path"].endswith(".mdl"))
        )
    }
    if root not in files or (not lamp and license_path not in files):
        raise RuntimeError(f"Missing pinned model or license for {name}")
    return files.items()


def download(root, name, relative, size):
    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Invalid asset path: {relative}")
    target = root.joinpath(*path.parts)
    if target.is_file() and target.stat().st_size == size:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    dataset, revision = model_source(name)
    url = f"{HUB}/datasets/{dataset}/resolve/{revision}/{quote(relative)}"
    with urlopen(url, timeout=60) as response, NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            copyfileobj(response, stream)
            stream.flush()
            if stream.tell() != size:
                raise RuntimeError(f"Incomplete download for {relative}")
            stream.close()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    names = list(dict.fromkeys((*MODELS.values(), *ALTERNATE_MODELS)))
    with ThreadPoolExecutor(max_workers=6) as executor:
        manifests = list(executor.map(runtime_files, names))
        jobs = [executor.submit(download, args.output, name, path, size)
                for name, manifest in zip(names, manifests) for path, size in manifest]
        for job in jobs:
            job.result()
    print(f"Downloaded or reused {len(jobs)} files for {len(names)} models in {args.output}")


if __name__ == "__main__":
    main()
