"""Information about how a generated file was made (tool version, date, data dictionary)."""

import datetime
import hashlib
import pathlib
import subprocess

import yaml

import data_dictionary


TOOLS_DIRECTORY = pathlib.Path(__file__).parent
# Written next to the generated CQL libraries: how they were made and the hash of each of them
MANIFEST_FILE = "generated.yaml"


def _git(directory, *args):
    try:
        process = subprocess.run(["git", *args], cwd=directory, capture_output=True, check=True, timeout=30)
        return process.stdout.decode().strip()
    except (subprocess.SubprocessError, OSError):
        return None


def generation_info():
    """How a generated file was made, as data."""
    directory, commit = data_dictionary.ensure_data_dictionary_clone()
    tool_commit = _git(TOOLS_DIRECTORY, "rev-parse", "HEAD")
    # Only the tool itself counts: the generated files in the other folders of the repository must not.
    changed = None if tool_commit is None else bool(
        _git(TOOLS_DIRECTORY, "status", "--porcelain", "--untracked-files=no", "--", "."))
    return {"tool_version": tool_commit,
            "tool_uncommitted_changes": changed,
            "generated_on": datetime.date.today(),
            "data_dictionary": {"repository": data_dictionary.REPOSITORY_URL,
                                "branch": data_dictionary.BRANCH,
                                "commit": commit,
                                "commit_date": _git(directory, "log", "-1", "--format=%cI", commit) or "unknown"}}


def file_hash(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def write_manifest(directory, files, **generated):
    """Write generated.yaml into the directory of the generated files.

    ``files`` maps the name of every file of this run to what is known about it; its hash is added here.
    So a file whose hash still matches is exactly what this tool version wrote."""
    directory = pathlib.Path(directory)
    document = {"generated": {**generated, **generation_info()},
                "files": {name: {**details, "sha256": file_hash(directory / name)}
                          for name, details in sorted(files.items())}}
    (directory / MANIFEST_FILE).write_text("# Generated file, do not edit.\n"
                                           + yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=200))


def write_generation_info(path, **generated):
    """Write how files were made to a file of its own: the block ``generated`` of generated.yaml.

    For generated parts of files that are written by hand otherwise (the tables in the QI definitions),
    so there is no folder of generated files to put a manifest in."""
    document = {"generated": {**generated, **generation_info()}}
    pathlib.Path(path).write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=200))


def check_manifest(directory):
    """Compare the generated files with generated.yaml. Returns the number of files and what does not match."""
    directory = pathlib.Path(directory)
    files = yaml.safe_load((directory / MANIFEST_FILE).read_text())["files"]
    problems = []
    for name, details in files.items():
        if not (directory / name).exists():
            problems.append(f"{name} is missing")
        elif file_hash(directory / name) != details["sha256"]:
            problems.append(f"{name} is not as it was generated")
    return len(files), problems
