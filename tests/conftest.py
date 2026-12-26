import pytest

from casepath import analyse, cli


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("log")
    cli.build(folder / "log.duckdb", folder / "sample-results", use_sample=True, score_final=True)
    return folder


@pytest.fixture
def db(built):
    with analyse.connect(built / "log.duckdb", read_only=True) as connection:
        yield connection
