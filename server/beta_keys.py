"""Manage browser beta keys using the realm's INTV_DATABASE_URL."""
import argparse
import os

import psycopg

import beta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list")
    commands.add_parser("create").add_argument("labels", nargs="+")
    for command in ("revoke", "regenerate"):
        commands.add_parser(command).add_argument("label")
    args = parser.parse_args()
    try:
        with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
            if args.action == "list":
                for row in beta.testers(db):
                    used = row["last_used"]
                    status = "revoked" if row["revoked_at"] else "active"
                    print(row["label"], status, used.isoformat() if used else "never", *row["heroes"])
                return
            if args.action == "create":
                keys = beta.issue(db, args.labels)
            else:
                keys = beta.change(db, args.label, regenerate=args.action == "regenerate")
    except ValueError as exc:
        parser.error(str(exc))
    for label, key in keys.items():
        print(label, key)
    if not keys:
        print(args.label, "revoked")


if __name__ == "__main__":
    main()
