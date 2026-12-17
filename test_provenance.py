"""Tests for generated.yaml, which says how the generated files were made.

Run from the tools directory: python3 test_provenance.py (or with pytest).
"""

import tempfile
from pathlib import Path

import yaml

import provenance


def _directory_with_manifest(directory):
    provenance.generation_info = lambda: {"tool_version": "abc", "generated_on": "2026-01-01"}
    (directory / "BodyHeight.cql").write_text("library BodyHeight\n")
    (directory / "Heparin.cql").write_text("library Heparin\n")
    provenance.write_manifest(directory, {"Heparin.cql": {"concept_sets": [{"concept_set_id": 49, "version": "1.0.0"}]},
                                          "BodyHeight.cql": {"concept_sets": []}}, project_id=5)
    return yaml.safe_load((directory / provenance.MANIFEST_FILE).read_text())


def test_the_manifest_has_how_the_files_were_made_and_a_hash_for_each_file():
    with tempfile.TemporaryDirectory() as directory:
        manifest = _directory_with_manifest(Path(directory))
    assert manifest["generated"] == {"project_id": 5, "tool_version": "abc", "generated_on": "2026-01-01"}
    assert list(manifest["files"]) == ["BodyHeight.cql", "Heparin.cql"]
    assert manifest["files"]["Heparin.cql"]["concept_sets"] == [{"concept_set_id": 49, "version": "1.0.0"}]
    assert len(manifest["files"]["Heparin.cql"]["sha256"]) == 64


def test_a_file_that_was_changed_or_removed_after_the_run_is_found():
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        _directory_with_manifest(directory)
        assert provenance.check_manifest(directory) == (2, [])
        (directory / "BodyHeight.cql").write_text("library BodyHeight\n// edited by hand\n")
        (directory / "Heparin.cql").unlink()
        assert provenance.check_manifest(directory) == (2, ["BodyHeight.cql is not as it was generated",
                                                           "Heparin.cql is missing"])


def test_how_files_were_made_can_be_written_to_a_file_of_its_own():
    provenance.generation_info = lambda: {"tool_version": "abc", "data_dictionary": {"branch": "umg/dev", "commit": "def"}}
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "concept-tables.yaml"
        provenance.write_generation_info(path, project_id=5)
        text = path.read_text()
    assert yaml.safe_load(text) == {"generated": {"project_id": 5, "tool_version": "abc",
                                                  "data_dictionary": {"branch": "umg/dev", "commit": "def"}}}
    # the workflow reads the values line by line, as from generated.yaml
    assert "  tool_version: abc\n" in text and "    commit: def\n" in text


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
    print(f"{len(tests)} tests passed")
