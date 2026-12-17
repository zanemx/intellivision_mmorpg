"""Manage beta-tester PINs for the web player.

    python beta_pins.py create ALICE BOB ...   one new account and PIN each
    python beta_pins.py list                   labels, heroes and last use
    python beta_pins.py revoke ALICE           stop that PIN and its browsers

Uses INTV_DATABASE_URL, like the server. PINs are printed only when made.
"""
import os
import sys

import psycopg

import beta


def main(args: list[str]) -> int:
    if not args or args[0] not in ("create", "list", "revoke"):
        print(__doc__)
        return 2
    with psycopg.connect(os.environ["INTV_DATABASE_URL"]) as db:
        if args[0] == "create":
            for label in args[1:]:
                print(f"{label:<16} {beta.create(db, label)}")
        elif args[0] == "revoke":
            for label in args[1:]:
                print(f"{label:<16} {'revoked' if beta.revoke(db, label) else 'not found'}")
        else:
            rows = db.execute("""
                SELECT b.label, b.last_used, string_agg(c.name, ' ' ORDER BY c.name)
                FROM beta_pins b LEFT JOIN characters c USING (player_id)
                GROUP BY b.label, b.last_used ORDER BY b.label""").fetchall()
            for label, last_used, heroes in rows:
                used = last_used.strftime("%Y-%m-%d %H:%M") if last_used else "never"
                print(f"{label:<16} {used:<17} {heroes or ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
