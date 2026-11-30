"""Tests for the concept sets of a project.

Run from the tools directory: python3 test_project.py (or with pytest).
"""

from terminology_from_data_dictionary import project


def _load(pinned_version, **arguments):
    project.load_project = lambda project_id: {"groups": [{"id": "group-default",
                                                           "conceptSets": [{"id": 1, "version": pinned_version}]}]}
    concept_sets = {1: {"id": 1, "name": "Body height", "version": "1.1.0", "expression": {"items": []}}}
    return project.load_project_concept_sets(5, concept_sets, {1: {"resolvedConcepts": []}}, **arguments)


def test_a_concept_set_in_its_current_version_is_used():
    entries = _load("1.1.0")
    assert [(entry.info.name, entry.version, entry.from_history) for entry in entries] == [("Body height", "1.1.0", False)]


def test_a_pinned_version_that_is_not_the_current_one_stops_the_generators():
    try:
        _load("1.0.0")
    except RuntimeError as error:
        assert "1 'Body height' (pinned 1.0.0, current 1.1.0)" in str(error)
        return
    raise AssertionError("an older pinned version should raise an error")


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
    print(f"{len(tests)} tests passed")
