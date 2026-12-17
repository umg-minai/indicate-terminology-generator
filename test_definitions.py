"""Tests for the comparison of the QI libraries with the QI definitions.

Run from the repository directory: python3 test_definitions.py (or with pytest).
"""

import contextlib
import io
import tempfile
from pathlib import Path

import yaml

import cql as cql_on_omop
import definitions
from provenance import MANIFEST_FILE
from terminology_from_data_dictionary import cql
from terminology_from_data_dictionary.markdown import format_markdown_table, injected_concept_sets
from terminology_from_data_dictionary.model import ConceptOutput, ConceptSetInfo, Output


def _concept_set(concept_set_id, name):
    return ConceptSetInfo({"id": concept_set_id, "name": name, "version": "1.0.0", "expression": {"items": []}}, {})


def _output(*concepts):
    """concepts: (concept id, name, concept set or None)"""
    return Output(list({info.concept_set_id: info for _, _, info in concepts if info}.values()),
                  [ConceptOutput(info, concept_id, name, False, vocabulary="SNOMED", domain="Device")
                   for concept_id, name, info in concepts],
                  "url", "commit")


ENDOTRACHEAL = _concept_set(299, "Endotracheal tube")
TRACHEOSTOMY = _concept_set(300, "Tracheostomy tube")
EXTUBATION = _concept_set(303, "Extubation")
LONG = _concept_set(1, "3-minute Diagnostic Interview for CAM-defined Delirium [3D-CAM]")


def _definition(names, *outputs, before="## Mapping\n\n", after="\n## Guidance\n"):
    return f"# Indicator\n\n{before}<!-- inject:{names} -->\n{format_markdown_table(list(outputs))}\n{after}"


def _cql_directory(directory, libraries, qi_libraries):
    """libraries: name -> output; written as generate-cql does, with the manifest."""
    files = {}
    for name, output in libraries.items():
        cql.write_cql_library(output, directory, name, name)
        files[f"{name}.cql"] = {"concept_sets": [{"concept_set_id": info.concept_set_id, "name": info.name,
                                                  "version": "1.0.0"} for info in output.concept_sets],
                                "sha256": "-"}
    (directory / MANIFEST_FILE).write_text(yaml.safe_dump({"generated": {}, "files": files}))
    for name in qi_libraries:
        (directory / f"{name}.cql").write_text(f"library {name}\n")


def test_the_concept_sets_of_a_definition_are_read_from_its_tables():
    text = _definition("Endotracheal tube|Extubation",
                       _output((4097216, "Endotracheal tube", ENDOTRACHEAL)),
                       _output((4148972, "Extubation of trachea", EXTUBATION), (1, "Added by hand", None)))
    assert injected_concept_sets(text) == {299: "Endotracheal tube", 303: "Extubation"}


def test_a_link_to_a_concept_set_outside_the_tables_does_not_count():
    link = "See [Tracheostomy tube (300)](https://indicate-eu.github.io/data-dictionary/#/concept-sets?id=300).\n\n"
    text = _definition("Endotracheal tube", _output((4097216, "Endotracheal tube", ENDOTRACHEAL)),
                       before=link, after="\n| a table | further down |\n" + link)
    assert injected_concept_sets(text) == {299: "Endotracheal tube"}


def test_brackets_in_a_concept_name_do_not_change_the_name_of_the_concept_set():
    oxygen = _concept_set(152, "Oxygen partial pressure in arterial blood")
    text = _definition("x", _output((3027801, "Oxygen [Partial pressure] in Arterial blood", oxygen)))
    assert "Oxygen \\[Partial pressure\\] in" in text  # the row has the brackets, escaped
    assert injected_concept_sets(text) == {152: "Oxygen partial pressure in arteri…"}


def test_a_long_name_is_read_as_the_table_shows_it():
    assert injected_concept_sets(_definition("x", _output((2100000000, "3D-CAM", LONG)))) == \
        {1: "3-minute Diagnostic Interview for C…"}


def test_a_qi_uses_all_concept_sets_of_a_library_of_which_it_uses_a_code():
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        _cql_directory(directory,
                       {"IntubationTube": _output((4097216, "Endotracheal tube", ENDOTRACHEAL),
                                                  (1076472, "Fenestrated tracheostomy tube", TRACHEOSTOMY)),
                        "Extubation": _output((4148972, "Extubation of trachea", EXTUBATION)),
                        "IntensiveCareVisit": _output((32037, "Intensive Care", None))}, [])
        libraries = definitions.generated_libraries(directory)
    assert libraries["IntubationTube"][0] == {4097216, 1076472}
    used = definitions.used_concept_sets({4097216: {"QI01", "QI02"}, 4148972: {"QI02"}, 32037: {"QI01"}, 5: {"QI09"}},
                                         libraries)
    assert used == {"QI01": {299: ("Endotracheal tube", "IntubationTube"), 300: ("Tracheostomy tube", "IntubationTube")},
                    "QI02": {299: ("Endotracheal tube", "IntubationTube"), 300: ("Tracheostomy tube", "IntubationTube"),
                             303: ("Extubation", "Extubation")}}


def _check(definition_files, usage):
    """Run the check on a CQL directory with a joined library, with the given definitions and the given
    answer of cql-on-omop. Returns the number of QIs that differ and the printed lines."""
    with tempfile.TemporaryDirectory() as directory:
        cql_directory, definitions_directory = Path(directory) / "cql", Path(directory) / "definitions"
        cql_directory.mkdir()
        definitions_directory.mkdir()
        _cql_directory(cql_directory,
                       {"IntubationTube": _output((4097216, "Endotracheal tube", ENDOTRACHEAL),
                                                  (1076472, "Fenestrated tracheostomy tube", TRACHEOSTOMY)),
                        "Extubation": _output((4148972, "Extubation of trachea", EXTUBATION))},
                       ["IndicateQi01Ventilation", "IndicateQi01VentilationDebug", "IndicateQi02Weaning"])
        for name, text in definition_files.items():
            (definitions_directory / name).write_text(text)
        original, printed = cql_on_omop.retrieve_qi_usage, io.StringIO()
        cql_on_omop.retrieve_qi_usage = lambda cql_directory, jar: usage
        try:
            with contextlib.redirect_stdout(printed):
                differing = definitions.check(definitions_directory, cql_directory)
        finally:
            cql_on_omop.retrieve_qi_usage = original
    return differing, printed.getvalue().splitlines()


USAGE = [{"id": "4097216", "usingLibraries": ["IndicateQi01Ventilation", "IndicateQi02Weaning"]},
         {"id": "4148972", "usingLibraries": ["IndicateQi02Weaning"]}]
BOTH_TUBES = _output((4097216, "Endotracheal tube", ENDOTRACHEAL), (1076472, "Fenestrated tracheostomy tube", TRACHEOSTOMY))


def test_libraries_and_definitions_that_agree_pass():
    differing, lines = _check({"qi00-template.md": "# Indicator ID\n",
                               "qi01-ventilation.md": _definition("Intubation tube", BOTH_TUBES),
                               "qi02-weaning.md": _definition("Intubation tube|Extubation", BOTH_TUBES,
                                                              _output((4148972, "Extubation of trachea", EXTUBATION)))},
                              USAGE)
    assert differing == 0
    assert lines == ["The 2 QI libraries use the concept sets that their definitions list"]


def test_a_difference_is_named_for_its_qi_with_the_side_that_has_the_concept_set():
    differing, lines = _check({"qi01-ventilation.md": _definition("Endotracheal tube|Extubation",
                                                                  _output((4097216, "Endotracheal tube", ENDOTRACHEAL)),
                                                                  _output((4148972, "Extubation of trachea", EXTUBATION))),
                               "qi02-weaning.md": _definition("Intubation tube|Extubation", BOTH_TUBES,
                                                              _output((4148972, "Extubation of trachea", EXTUBATION)))},
                              USAGE)
    assert differing == 1
    assert lines == ["QI01: IndicateQi01Ventilation and qi01-ventilation.md differ",
                     "  only in the CQL:        Tracheostomy tube (300), in IntubationTube",
                     "  only in the definition: Extubation (303)",
                     "1 of 2 QI libraries do not use the concept sets that their definition lists"]


def test_a_qi_library_without_a_definition_and_a_definition_without_a_library_differ():
    differing, lines = _check({"qi02-weaning.md": _definition("Intubation tube|Extubation", BOTH_TUBES,
                                                              _output((4148972, "Extubation of trachea", EXTUBATION))),
                               "qi05-prevention.md": _definition("Extubation",
                                                                 _output((4148972, "Extubation of trachea", EXTUBATION)))},
                              USAGE)
    assert differing == 2
    assert lines[0] == "QI01: IndicateQi01Ventilation and no definition differ"
    assert lines[2:4] == ["QI05: no QI library and qi05-prevention.md differ", "  only in the definition: Extubation (303)"]


def test_a_manifest_without_names_still_says_which_library_has_the_concept_set():
    used = {"QI01": {300: (None, "IntubationTube")}}
    lines, _ = definitions.compare(["IndicateQi01Ventilation"], {"QI01": ("qi01-ventilation.md", {})}, used)
    assert lines[1] == "  only in the CQL:        concept set 300, in IntubationTube"


def test_definitions_without_tables_are_an_error():
    try:
        _check({"qi01-ventilation.md": "# Indicator 01\n"}, USAGE)
    except RuntimeError:
        return
    raise AssertionError("definitions without a table should raise an error")


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
    print(f"{len(tests)} tests passed")
