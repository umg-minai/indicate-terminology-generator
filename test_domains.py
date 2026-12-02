import pytest

from terminology_from_data_dictionary.cql import write_cql_library_to_file
from terminology_from_data_dictionary.model import ConceptOutput, Output


def library(tmp_path, domains, concepts_define=None):
    concepts = [ConceptOutput(None, 100 + number, f"Code {number}", False, "SNOMED", str(number), domain=domain)
                for number, domain in enumerate(domains)]
    filename = tmp_path / "Lib.cql"
    write_cql_library_to_file(Output([], concepts, "url", "commit"), filename, "Lib", "Extubation",
                              concepts_define)
    return filename.read_text()


def test_one_domain_gives_one_concept(tmp_path):
    text = library(tmp_path, ["Procedure", "Procedure"])
    assert text.count("\nconcept ") == 1
    assert "Extubation (" not in text


def test_several_domains_give_one_concept_each(tmp_path):
    text = library(tmp_path, ["Procedure", "Observation", "Procedure"])
    assert text.count("\nconcept ") == 2
    assert "Extubation (Procedure)" in text
    assert "Extubation (Observation)" in text


def test_concepts_define_needs_one_domain(tmp_path):
    with pytest.raises(RuntimeError, match="several domains"):
        library(tmp_path, ["Procedure", "Observation"], concepts_define="Concepts")
