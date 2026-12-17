"""Compare the concept sets that the QI libraries use with the ones that the QI definitions list.

Both sides are read as they are: the tables under the inject comments of indicate-qi-definitions and
the generated libraries of cql-indicate-qi with their generated.yaml. The data dictionary is not needed.
"""

import re
from pathlib import Path

import yaml

import cql as cql_on_omop
from provenance import MANIFEST_FILE
from terminology_from_data_dictionary.markdown import injected_concept_sets


# a code of a generated library, as write_cql_library_to_file writes it
CODE = re.compile(r"""^code\s+"(?:[^"\\]|\\.)*":\s*'(\d+)'\s+from\s""", re.MULTILINE)


def listed_concept_sets(definitions_directory):
    """For every QI (QI01, ...) the file of its definition and the concept sets in its tables: id -> name."""
    result = {}
    for path in sorted(Path(definitions_directory).glob("qi[0-9][0-9]-*.md")):
        qi = "QI" + path.name[2:4]
        if qi in result:
            raise RuntimeError(f"{result[qi][0]} and {path.name} both define {qi}")
        result[qi] = (path.name, injected_concept_sets(path.read_text()))
    return result


def generated_libraries(cql_directory):
    """The generated libraries of a directory of CQL libraries, as generated.yaml lists them:
    name -> (the concept ids of its codes, its concept sets)."""
    cql_directory = Path(cql_directory)
    manifest = yaml.safe_load((cql_directory / MANIFEST_FILE).read_text())
    return {Path(filename).stem: ({int(code) for code in CODE.findall((cql_directory / filename).read_text())},
                                  details.get("concept_sets", []))
            for filename, details in manifest["files"].items()}


def used_concept_sets(qi_of_concept, libraries):
    """For every QI the concept sets of the generated libraries that it uses: id -> (name, library).

    A QI uses a library if it uses one of its codes, and then all concept sets of the library: a joined
    library and the library of a category have several. A library of concepts that are in no concept set
    of the data dictionary (Intensive Care Visit, ...) has none, so it is not compared."""
    result = {}
    for library, (codes, concept_sets) in libraries.items():
        for qi in set().union(*(qi_of_concept.get(code, set()) for code in codes)):
            for concept_set in concept_sets:
                result.setdefault(qi, {})[concept_set["concept_set_id"]] = (concept_set.get("name"), library)
    return result


def compare(qi_library_names, listed, used):
    """The lines that say what differs, and the number of QIs that differ."""
    library_of = {"QI" + name[len("IndicateQi"):][:2]: name for name in qi_library_names}
    lines = []
    differing = 0
    for qi in sorted(set(library_of) | set(listed)):
        filename, in_definition = listed.get(qi, (None, {}))
        in_cql = used.get(qi, {})
        if qi not in library_of and not in_definition:
            continue  # a file without tables and without a library, such as the template
        # a generated.yaml written before the names were added has only the ids
        only_cql = [(f"{name} ({concept_set_id})" if name else f"concept set {concept_set_id}") + f", in {library}"
                    for concept_set_id, (name, library) in sorted(in_cql.items()) if concept_set_id not in in_definition]
        only_definition = [f"{name} ({concept_set_id})"
                           for concept_set_id, name in sorted(in_definition.items()) if concept_set_id not in in_cql]
        if not (only_cql or only_definition):
            continue
        differing += 1
        lines.append(f"{qi}: {library_of.get(qi, 'no QI library')} and {filename or 'no definition'} differ")
        if only_cql:
            lines.append("  only in the CQL:        " + "; ".join(only_cql))
        if only_definition:
            lines.append("  only in the definition: " + "; ".join(only_definition))
    return lines, differing


def check(definitions_directory, cql_directory=None, jar=cql_on_omop.JAR_FILENAME):
    """Print where a QI library uses other concept sets than the tables of its definition list.
    Returns the number of QIs that differ."""
    cql_directory = cql_on_omop.configured_cql_directory(cql_directory)
    listed = listed_concept_sets(definitions_directory)
    if not any(concept_sets for _, concept_sets in listed.values()):
        raise RuntimeError(f"No QI definition with a table under an inject comment found in {definitions_directory}")
    qi_of_concept = cql_on_omop.qi_of_concepts(cql_on_omop.retrieve_qi_usage(cql_directory, jar))
    used = used_concept_sets(qi_of_concept, generated_libraries(cql_directory))
    qi_library_names = cql_on_omop.qi_libraries(cql_directory)
    lines, differing = compare(qi_library_names, listed, used)
    for line in lines:
        print(line)
    if differing:
        print(f"{differing} of {len(qi_library_names)} QI libraries do not use the concept sets that their definition lists")
    else:
        print(f"The {len(qi_library_names)} QI libraries use the concept sets that their definitions list")
    return differing
