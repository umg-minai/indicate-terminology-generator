import typer
from pathlib import Path
from typing import Optional
import cql
import data_dictionary
import definitions
import provenance
import terminology_from_data_dictionary
import synchronize_terminology
import update_project as update_project_implementation

app = typer.Typer()


@app.callback()
def main(data_dictionary_repository: str = typer.Option(data_dictionary.DEFAULT_REPOSITORY_URL,
                                                        envvar="INDICATE_DATA_DICTIONARY_REPOSITORY",
                                                        help="Git URL of the data dictionary repository"),
         data_dictionary_branch: str = typer.Option(data_dictionary.DEFAULT_BRANCH,
                                                    envvar="INDICATE_DATA_DICTIONARY_BRANCH",
                                                    help="Branch of the data dictionary repository"),
         cql_directory: Optional[Path] = typer.Option(None, envvar="INDICATE_CQL_DIRECTORY",
                                                      help="Directory with the CQL libraries (the cql folder of cql-indicate-qi)")):
    data_dictionary.configure(data_dictionary_repository, data_dictionary_branch)
    cql.configure(cql_directory)


@app.command()
def generate_cql(output_directory: Path):
    terminology_from_data_dictionary.generate_cql(output_directory)


@app.command()
def check_generated(directory: Path):
    """Check that the generated CQL libraries are as generate-cql wrote them (hashes in generated.yaml)."""
    count, problems = provenance.check_manifest(directory)
    for problem in problems:
        print(problem)
    if problems:
        raise typer.Exit(1)
    print(f"{count} generated files are as they were generated")


@app.command()
def generate_markdown(output_directory: Path,
                      manifest: Optional[Path] = typer.Option(None, help="Write how the tables were made (tool version, data dictionary commit) to this file")):
    terminology_from_data_dictionary.generate_markdown(output_directory, manifest=manifest)


@app.command()
def synchronize():
    synchronize_terminology.synchronize()


@app.command()
def update_project():
    update_project_implementation.update()


@app.command()
def project_concept_sets(project_id: int = 5):
    terminology_from_data_dictionary.print_project_concept_sets(project_id)


@app.command()
def generate_concept_set_list(output_file: Path,
                              project_id: int = 5,
                              cql_directory: Optional[Path] = typer.Option(None, help="Directory with the CQL libraries; cql-on-omop finds out which QI uses a concept. Default: --cql-directory of the tool"),
                              jar: Path = typer.Option("cql-on-omop.jar", help="cql-on-omop 1.1.16 or newer")):
    terminology_from_data_dictionary.generate_concept_set_list(output_file, project_id, cql_directory, jar)


@app.command()
def check_definitions(definitions_directory: Path,
                      cql_directory: Optional[Path] = typer.Option(None, help="Directory with the CQL libraries. Default: --cql-directory of the tool"),
                      jar: Path = typer.Option("cql-on-omop.jar", help="cql-on-omop 1.1.16 or newer")):
    """Check that every QI library uses the concept sets that the tables of its definition list (a checkout of indicate-qi-definitions)."""
    if definitions.check(definitions_directory, cql_directory, jar):
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
