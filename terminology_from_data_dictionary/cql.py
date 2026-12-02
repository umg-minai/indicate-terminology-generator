import re
import unicodedata
from collections import Counter
from pathlib import Path

from provenance import MANIFEST_FILE
from terminology_from_data_dictionary.model import Output


def unique_code_names(concepts):
    """The names of the codes of a library, in the order of ``concepts``.

    Every code name ends with the vocabulary of the code, for example "Body weight (LOINC)". So a code never
    has the name of a concept, and codes of the same name from different vocabularies stay apart. If two codes
    still have the same name (same vocabulary), the concept id is appended."""
    names = []
    for concept in concepts:
        if not concept.vocabulary:
            raise RuntimeError(f"The vocabulary of the concept {concept.concept_id} '{concept.name}' is not known. "
                               "Set vocabulary for it in config.yaml.")
        names.append(f"{concept.name} ({concept.vocabulary})")
    counts = Counter(names)
    return [name if counts[name] == 1 else f"{name} {concept.concept_id}"
            for name, concept in zip(names, concepts)]


def quoted(name: str) -> str:
    """A name as a quoted CQL identifier. A backslash or double quote in the name is escaped."""
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_cql_library_to_file(output: Output, filename, library_name, concept_definition_name,
                              concepts_define=None):
    """Writes drug concepts to a CQL file."""
    print(f"Writing {len(output.concept_sets)} concept sets to {filename}")
    concept_sets_sorted = sorted(output.concept_sets, key=lambda x: x.name)
    concept_sets_comments = ("// Concept set(s)\n" if output.concept_sets
                             else "// Custom concept set defined in config.yaml\n")
    for concept_set in concept_sets_sorted:
        concept_set_name = concept_set.name
        concept_set_size = len(concept_set.expression)
        concept_set_version = concept_set.concept_set.get("version")
        concept_set_modification_date = concept_set.concept_set.get("modifiedDate")
        concept_sets_comments += (f"// * {concept_set_name}, version {concept_set_version} "
                                  f"({concept_set_size} direct entries) [modified {concept_set_modification_date}]\n")

    prioritized = [concept for concept in output.concepts if concept.priority is not None]
    # the priority function needs the model (OMOP.Concept) and OMOPHelpers (convert to System.Code)
    using_line = "using OMOP version 'v5.4'\n\n" if prioritized else ""
    extra_include = (("include OMOPFunctions\n" if concepts_define else "")
                     + ("include OMOPHelpers\n" if prioritized else ""))
    with open(filename, 'w') as file:
        file.write(f"""// This file has been generated automatically.
// {MANIFEST_FILE} says by which tool version and from which data dictionary commit.
//
{concept_sets_comments}
// Do not edit

library {quoted(library_name)}

{using_line}{extra_include}include IndicateQiElements called E

""")
        # Write individual codes
        sorted_concepts = sorted(output.concepts, key=lambda x: (x.name.lower(), x.concept_id))
        names = [quoted(name) for name in unique_code_names(sorted_concepts)]
        max_length = max(len(name) for name in names)
        for concept_output, name in zip(sorted_concepts, names):
            padded_name = f'{name}:' + ' ' * (max_length - len(name))
            system = 'E."OMOPSV Hierarchy"' if concept_output.descendants else 'E.OMOPSV'
            file.write(f"code {padded_name} '{concept_output.concept_id}' from {system}\n")
        # Write concept
        # one concept per domain, so that every concept has codes of one OMOP domain only
        domains = sorted({concept.domain for concept in sorted_concepts})
        if len(domains) > 1 and concepts_define:
            raise RuntimeError(f"{library_name}: concepts_define cannot be used with concepts of several domains")
        for domain in domains:
            domain_names = [name for concept, name in zip(sorted_concepts, names) if concept.domain == domain]
            concept_name = (concept_definition_name if len(domains) == 1
                            else f"{concept_definition_name} ({domain or 'other'})")
            concept_lines = ',\n  '.join(domain_names)
            file.write(f"""
concept {quoted(concept_name)}: {{
  {concept_lines}
}}
""")
        if concepts_define:
            file.write(f"""
define {quoted(concepts_define)}:
  ({quoted(concept_definition_name)}.codes) c return all OMOPFunctions.ToOMOPConcept(c)
""")
        if prioritized:
            name_of = {concept.concept_id: name for concept, name in zip(sorted_concepts, names)}
            cases = [(name_of[concept.concept_id], concept.priority)
                     for concept in sorted(prioritized, key=lambda concept: (concept.priority, concept.concept_id))]
            width = max(len(name) for name, _ in cases)
            case_lines = "\n".join(f"               when {name.ljust(width)} then {priority}" for name, priority in cases)
            file.write(f"""
define function {quoted(concept_definition_name + " Priority")}(omopConcept OMOP.Concept):
  // Preference order of the concepts, from config.yaml: a concept with a lower number is preferred
  // over a concept with a higher number. Other concepts have no priority (null).
  (1) _
    let systemCode: convert omopConcept to System.Code
      return case systemCode
{case_lines}
               else {" " * width}      null
             end
""")


def write_cql_library(output: Output, cql_directory: Path, library_name: str, concept_definition_name,
                      concepts_define=None):
    filename = cql_directory /  f"{library_name}.cql"
    write_cql_library_to_file(output, filename, library_name, concept_definition_name, concepts_define)
    return filename


# Symbols that are spelled out in a library name, for example "Driving Pressure (ΔP)" becomes "DrivingPressureDeltaP"
SYMBOL_NAMES = {"Δ": "Delta", "δ": "Delta", "α": "Alpha", "β": "Beta", "γ": "Gamma", "µ": "Micro", "μ": "Micro"}


def cql_library_name(concept_set_name: str) -> str:
    """Turn a concept set name into a name for a CQL library and its file.

    Everything that is not a letter or a digit (spaces, commas, brackets, ...) is removed and every
    word starts with a capital letter, for example "Glucose in blood" becomes "GlucoseInBlood".
    Symbols such as "Δ" are spelled out ("Delta") and accents are dropped. Any other letter that is not
    ASCII is an error, so that the name has to be chosen explicitly. Digits stay as they are: "4 A's Test"
    becomes "4AsTest". Such a library is included with its name in quotes: include "4AsTest"."""
    text = "".join(SYMBOL_NAMES.get(character, character) for character in concept_set_name)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(character for character in text if not unicodedata.combining(character))
    text = re.sub(r"['\u2019]", "", text)  # "A's" becomes "As", not "A S"
    unknown = sorted({character for character in text if character.isalpha() and not character.isascii()})
    if unknown:
        raise RuntimeError(f"The concept set name '{concept_set_name}' has letters that cannot be used in a CQL "
                           f"library name: {' '.join(unknown)}")
    words = re.findall(r"[A-Za-z0-9]+", text)
    name = "".join(word[0].upper() + word[1:] for word in words)
    if not name:
        raise RuntimeError(f"Cannot make a CQL library name from the concept set name '{concept_set_name}'")
    return name


def check_cql_library_names(concept_set_names):
    """Return a dict from library name to concept set name. Raise an error if two concept sets would get the
    same library name, also if they have the same name: the second library would overwrite the first."""
    names = dict()
    for concept_set_name in concept_set_names:
        library_name = cql_library_name(concept_set_name)
        if names.get(library_name) == concept_set_name:
            raise RuntimeError(f"The name '{concept_set_name}' is used twice, so two CQL libraries would be named {library_name}")
        if library_name in names:
            raise RuntimeError(f"The concept sets '{names[library_name]}' and '{concept_set_name}' both give the CQL library name {library_name}")
        names[library_name] = concept_set_name
    return names
