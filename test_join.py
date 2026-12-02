import pytest
from pydantic import ValidationError

from terminology_from_data_dictionary.model import Configuration, JoinMapping


def configuration(*mappings):
    return Configuration.model_validate({"mappings": list(mappings)})


def join(name="PEEP", members=("A", "B")):
    return {"name": name, "join": list(members)}


def test_a_join_is_read():
    result = configuration({"name": "A"}, {"name": "B"}, join())
    assert isinstance(result.mappings[2], JoinMapping)


def test_a_join_needs_two_concept_sets():
    with pytest.raises(ValidationError):
        configuration(join(members=("A",)))


def test_a_concept_set_is_in_one_join_only():
    with pytest.raises(ValidationError, match="more than one join"):
        configuration(join("X", ("A", "B")), join("Y", ("B", "C")))


def test_a_member_must_be_used():
    with pytest.raises(ValidationError, match="used: false"):
        configuration({"name": "A", "used": False}, join())


def test_the_name_of_a_join_is_not_used_twice():
    with pytest.raises(ValidationError, match="another entry"):
        configuration({"name": "PEEP"}, join())
