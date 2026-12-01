"""Tests for the priority function in the generated CQL libraries.

Run from the repository directory: python3 test_priority.py (or with pytest).
"""

import re
import tempfile
from pathlib import Path

from terminology_from_data_dictionary import cql
from terminology_from_data_dictionary.model import ConceptOutput, Output


def _library(concepts):
    with tempfile.TemporaryDirectory() as directory:
        cql.write_cql_library(Output([], concepts, "url", "commit"), Path(directory), "Test", "Tidal volume (Vt)")
        return (Path(directory) / "Test.cql").read_text()


def _concept(concept_id, name, vocabulary, priority=None):
    return ConceptOutput(None, concept_id, name, False, vocabulary=vocabulary, priority=priority)


def test_a_library_with_priorities_gets_a_function_that_orders_the_concepts():
    text = _library([_concept(3, "Tidal volume setting Ventilator", "LOINC", 3),
                     _concept(1, "Inspiratory tidal volume", "SNOMED", 1),
                     _concept(2, "Spontaneous tidal volume", "SNOMED", 2),
                     _concept(4, "Expiratory tidal volume", "SNOMED")])
    assert 'define function "Tidal volume (Vt) Priority"(omopConcept OMOP.Concept):' in text
    assert re.findall(r'when "([^"]+)"\s+then (\d+)', text) == [("Inspiratory tidal volume (SNOMED)", "1"),
                                                               ("Spontaneous tidal volume (SNOMED)", "2"),
                                                               ("Tidal volume setting Ventilator (LOINC)", "3")]
    assert "else" in text and "null" in text


def test_the_function_needs_the_model_and_the_helpers():
    text = _library([_concept(1, "Inspiratory tidal volume", "SNOMED", 1)])
    assert "using OMOP version 'v5.4'\n" in text
    assert "include OMOPHelpers\n" in text
    assert text.index("using OMOP") < text.index("include OMOPHelpers") < text.index("include IndicateQiElements")


def test_a_library_without_priorities_has_no_function():
    text = _library([_concept(1, "Body height", "LOINC"), _concept(2, "Standing height", "SNOMED")])
    assert "Priority" not in text and "using OMOP" not in text and "OMOPHelpers" not in text


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
    print(f"{len(tests)} tests passed")
