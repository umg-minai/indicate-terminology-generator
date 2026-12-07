"""Tests for the CQL library names.

Run from the tools directory: python3 test_cql.py (or with pytest).
"""

import re
import tempfile
from types import SimpleNamespace
from pathlib import Path

from terminology_from_data_dictionary import category_members, cql
from terminology_from_data_dictionary.cql import check_cql_library_names, cql_library_name
from terminology_from_data_dictionary.model import CategoryMapping, ConceptOutput, ConceptSetMapping, Output


def expect_error(function, *arguments):
    try:
        function(*arguments)
    except RuntimeError:
        return
    raise AssertionError(f"{function.__name__}{arguments} should raise an error")


def test_names_are_made_of_the_words():
    assert cql_library_name("Glucose in blood") == "GlucoseInBlood"
    assert cql_library_name("Tidal volume (Vt)") == "TidalVolumeVt"
    assert cql_library_name("Insulin, Regular, Human") == "InsulinRegularHuman"


def test_digits_stay_as_they_are():
    # a name can start with a digit: such a library is included with its name in quotes
    assert (cql_library_name("3-minute Diagnostic Interview for CAM-defined Delirium (3D-CAM)")
            == "3MinuteDiagnosticInterviewForCAMDefinedDelirium3DCAM")
    assert cql_library_name("4 A\'s Test for Delirium Screening") == "4AsTestForDeliriumScreening"
    assert cql_library_name("12-lead ECG") == "12LeadECG"


def test_symbols_and_accents():
    assert cql_library_name("Driving Pressure (\u0394P)") == "DrivingPressureDeltaP"
    assert cql_library_name("R\u00e9animation") == "Reanimation"
    expect_error(cql_library_name, "Test \u0436")


def test_an_empty_name_is_an_error():
    expect_error(cql_library_name, "(-)")


def test_two_concept_sets_must_not_give_the_same_name():
    assert check_cql_library_names(["Glucose in blood", "Body height"]) == {
        "GlucoseInBlood": "Glucose in blood", "BodyHeight": "Body height"}
    expect_error(check_cql_library_names, ["Insulin, Regular", "Insulin Regular"])
    # the same name twice would write the same file twice
    expect_error(check_cql_library_names, ["Insulin Ingredients", "Insulin Ingredients"])


def test_an_entry_has_a_cql_library_unless_it_says_otherwise():
    assert ConceptSetMapping(name="Body height").cql is True
    assert ConceptSetMapping(name="Heparin", cql=False).cql is False


def test_an_entry_can_say_that_its_concept_set_is_not_used():
    assert ConceptSetMapping(name="Body height").used is True
    assert ConceptSetMapping(name="Intrinsic PEEP", used=False).used is False
    try:  # settings for the concepts of a concept set that is not used are a mistake
        ConceptSetMapping(name="Intrinsic PEEP", used=False, exclude=[{"concept_id": 1, "name": "a"}])
    except ValueError:
        return
    raise AssertionError("used: false with exclude should raise an error")


def test_a_misspelled_setting_of_a_concept_is_an_error():
    for settings in ({"concepts": [{"concept_id": 1, "name": "a", "priorty": 2}]},
                     {"exclude": [{"concept_id": 1, "name": "a", "vocabulry": "LOINC"}]}):
        try:
            ConceptSetMapping(name="Body height", **settings)
        except ValueError:
            continue
        raise AssertionError(f"{settings} should raise an error")


def _library_text(concepts_define):
    output = Output([], [ConceptOutput(None, 1, "insulin a", False, vocabulary="RxNorm"),
                         ConceptOutput(None, 2, "insulin b", False, vocabulary="RxNorm")],
                    "url", "commit")
    with tempfile.TemporaryDirectory() as directory:
        cql.write_cql_library(output, Path(directory), "InsulinIngredients", "Insulin Ingredients", concepts_define)
        return (Path(directory) / "InsulinIngredients.cql").read_text()


def test_a_library_can_have_a_definition_that_lists_its_concepts_as_omop_concepts():
    text = _library_text("Insulin Ingredient Concepts")
    assert "include OMOPFunctions\n" in text
    assert 'define "Insulin Ingredient Concepts":' in text
    assert '("Insulin Ingredients".codes) c return all OMOPFunctions.ToOMOPConcept(c)' in text


def test_a_library_has_no_such_definition_unless_asked_for():
    text = _library_text(None)
    assert "OMOPFunctions" not in text and "\ndefine " not in text


def test_a_library_names_generated_yaml_instead_of_the_tool_version_and_the_date():
    text = _library_text(None)
    assert "generated.yaml" in text and "Tool version" not in text and "Generated on" not in text
    assert text == _library_text(None)  # nothing in a library changes from run to run


def _code_names(concepts):
    with tempfile.TemporaryDirectory() as directory:
        cql.write_cql_library(Output([], concepts, "url", "commit"), Path(directory), "Test", "Test")
        text = (Path(directory) / "Test.cql").read_text()
    codes = re.findall(r'^code "([^"]+)":', text, re.M)
    block = re.search(r'^concept "Test": \{\n(.*?)\n\}', text, re.S | re.M).group(1)
    assert re.findall(r'"([^"]+)"', block) == codes  # the concept lists the same names
    return codes


def test_every_code_name_ends_with_its_vocabulary():
    codes = _code_names([ConceptOutput(None, 4099154, "Body weight", False, vocabulary="SNOMED"),
                         ConceptOutput(None, 3025315, "Body weight", False, vocabulary="LOINC"),
                         ConceptOutput(None, 4178502, "Body weight measure", False, vocabulary="SNOMED")])
    assert codes == ["Body weight (LOINC)", "Body weight (SNOMED)", "Body weight measure (SNOMED)"]


def test_the_concept_id_is_added_if_the_vocabulary_does_not_tell_them_apart():
    codes = _code_names([ConceptOutput(None, 2, "Pressure", False, vocabulary="LOINC"),
                         ConceptOutput(None, 1, "Pressure", False, vocabulary="LOINC")])
    assert codes == ["Pressure (LOINC) 1", "Pressure (LOINC) 2"]


def test_a_code_needs_a_vocabulary():
    expect_error(_code_names, [ConceptOutput(None, 3, "Flow", False)])


def test_a_double_quote_in_a_name_is_escaped():
    concepts = [ConceptOutput(None, 1, 'Wipes 5" wide', False, vocabulary="RxNorm")]
    with tempfile.TemporaryDirectory() as directory:
        cql.write_cql_library(Output([], concepts, "url", "commit"), Path(directory), "Test", 'A "new" set')
        text = (Path(directory) / "Test.cql").read_text()
    assert 'code "Wipes 5\\" wide (RxNorm)": \'1\' from B.OMOPSV\n' in text
    assert 'concept "A \\"new\\" set": {\n  "Wipes 5\\" wide (RxNorm)"\n}' in text


def test_the_concept_sets_of_a_category_are_found():
    mappings = [CategoryMapping(name="AnticoagulationDrugs", category="Medications", subcategory="Anticoagulants"),
                ConceptSetMapping(name="Body height")]
    outputs = [Output([SimpleNamespace(name="Lepirudin"), SimpleNamespace(name="Apixaban")], [], "url", "commit"),
               Output([SimpleNamespace(name="Body height")], [], "url", "commit")]
    assert category_members(SimpleNamespace(mappings=mappings), outputs) == {"Lepirudin", "Apixaban"}


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
    print(f"{len(tests)} tests passed")
