"""casepath build | app"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from . import analyse, ingest, predict, sample

DATA = Path(".data")


def build(database: Path, results: Path, use_sample: bool, score_final: bool = False) -> None:
    if use_sample:
        with tempfile.TemporaryDirectory() as folder:
            ingest.load(sample.write(Path(folder) / "sample.xes"), database)
    else:
        ingest.load(ingest.download(DATA / "log.xes.gz"), database)
    with analyse.connect(database) as db:
        analyse.build_tables(db)
        analyse.save(results / "process.json", analyse.everything(db))
        predict.run(db, results, score_final)


def main() -> None:
    parser = argparse.ArgumentParser(prog="casepath", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("build", help="download the log (30 MB) and measure the process")
    make.add_argument("--sample", action="store_true", help="use a small invented log instead")
    make.add_argument("--score-final", action="store_true", help="also score the final period")
    app = commands.add_parser("app", help="open the app")
    app.add_argument("--port", type=int, default=8200)
    app.add_argument("--sample", action="store_true", help="show the invented log")
    options = parser.parse_args()
    database = DATA / ("sample.duckdb" if options.sample else "casepath.duckdb")
    results = DATA / "sample-results" if options.sample else Path("results")
    if options.command == "build":
        build(database, results, options.sample, options.score_final)
        print(f"Done. Results are in {results}.")
        return
    if not database.exists():
        sys.exit("Run `casepath build" + (" --sample" if options.sample else "") + "` first.")
    import uvicorn

    from .app import create_app

    print(f"Casepath is at http://127.0.0.1:{options.port}")
    uvicorn.run(
        create_app(database, results), host="127.0.0.1", port=options.port, log_level="warning"
    )


if __name__ == "__main__":
    main()
