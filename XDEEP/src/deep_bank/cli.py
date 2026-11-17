"""Small CLI for validating the protocol and generating development fixtures."""
import argparse
import json
from pathlib import Path
import sys

from .generator import generate
from .coverage import write_taxonomy_audit
from .protocol import load_protocol, protocol_summary


def main(argv=None):
    parser = argparse.ArgumentParser(prog="deep-bank")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="check the development protocol without data generation")
    validate.add_argument("--configs", type=Path, default=Path("configs"))
    validate.add_argument("--require-final", action="store_true")
    generation = commands.add_parser("generate", help="generate only a development data set")
    generation.add_argument("--configs", type=Path, default=Path("configs"))
    generation.add_argument("--output-dir", type=Path, required=True)
    audit = commands.add_parser("audit-taxonomy", help="audit all original categories and merchant/template deficits")
    audit.add_argument("--configs", type=Path, default=Path("configs"))
    audit.add_argument("--output-dir", type=Path, required=True)
    audit.add_argument("--development-dir", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            result = protocol_summary(load_protocol(args.configs))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 2 if args.require_final and not result["final_ready"] else 0
        if args.command == "audit-taxonomy":
            result = write_taxonomy_audit(args.configs, args.output_dir, args.development_dir)
        else:
            result = generate(args.configs, args.output_dir)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, KeyError, OSError, TypeError) as error:
        print(f"deep-bank: {error}", file=sys.stderr)
        return 2
