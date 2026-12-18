"""The ``shelley-db`` command line. Today: ``build``."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from shelley_db import build
from shelley_db.sources import rsec
from shelley_db.sources.base import SourceError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shelley-db", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="read every source and write the catalogue")
    b.add_argument(
        "--out", type=Path, default=Path("build"), help="folder for shelley.db"
    )
    b.add_argument(
        "--data-dir", type=Path, default=Path("data"), help="exports and copies"
    )
    b.add_argument("--version", help="build id (default: today's UTC date)")
    b.add_argument("--rsec-ref", default=rsec.DEFAULT_REF, help="RSEc branch or tag")
    b.add_argument(
        "--rsec-content", type=Path, help="existing RSEc checkout, skips the clone"
    )
    b.add_argument("--workdir", type=Path, help="scratch folder for the RSEc clone")
    b.add_argument("--no-data", action="store_true", help="skip exports and copies")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        report = build.build(
            args.out,
            args.data_dir,
            version=args.version,
            rsec_ref=args.rsec_ref,
            rsec_content=args.rsec_content,
            workdir=args.workdir,
            no_data=args.no_data,
        )
    except (SourceError, build.BuildError) as exc:
        print(f"shelley-db: error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {report.db_path} (version {report.version})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
