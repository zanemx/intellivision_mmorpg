"""Two practice heroes to test parties without another player online.

    python3 tools/party_bots.py --invite YOURHERO [--area 1] [--realm URL]

Starts two bot heroes (ABOT, a priest, and ZBOT, a mage) in one room. Stand
in that room with your own hero. ABOT invites you (answer JOIN PARTY? with
ENTER), then ABOT invites ZBOT, who accepts, so you get a full party of three.
Without --invite the bots only wait in the room and accept any invite, so you
can invite them from your own party screen (keypad 0, PARTY...).

While running, the bots stand at the room's arrival spot and each says a
quick-chat phrase every few seconds (they show at your lower left), and your
upper left shows their party vitals (AB and ZB with health and energy, full
since they don't fight); the party screen shows their ping. Leave the room and the vitals stay. Ctrl+C stops them; they
leave the party and go offline.

The bots' tokens are kept in ~/.lelia-party-bots.json so later runs reuse the
same two heroes instead of creating new ones. Standard library only.
"""
import argparse
import json
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

FINKEEP = "https://paralellia.73-114-44-177.sslip.io"
STORE = Path.home() / ".lelia-party-bots.json"
# Name, class (0 warrior, 1 priest, 2 mage), race (dwarf/elf/human = 0/1/2).
BOTS = (("ABOT", 1, 1), ("ZBOT", 2, 2))
PHRASES = 7  # YES, NO, COME HERE, ATTACK, STOP, HEAL ME, PROTECT ME


class Realm:
    def __init__(self, origin: str):
        self.origin = origin.rstrip("/")

    def post(self, path: str, token: str = "") -> str:
        request = urllib.request.Request(f"{self.origin}/v1/{path}", data=token.encode("ascii"),
                                         method="POST")
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.read().decode("latin-1")


def load_tokens(realm: Realm) -> dict:
    saved = json.loads(STORE.read_text()) if STORE.exists() else {}
    tokens = saved.get(realm.origin, {})
    for name, hero_class, race in BOTS:
        if name not in tokens:
            tokens[name] = realm.post("players")
            reply = realm.post(f"characters/0/{race}/{hero_class}/0/{name}", tokens[name])
            if reply.strip() not in ("OK", ""):
                print(f"{name}: {reply.strip()[:40]}")
        saved[realm.origin] = tokens
        STORE.write_text(json.dumps(saved, indent=1))
    for name, _, _ in BOTS:
        realm.post(f"characters/{name}/enter", tokens[name])
    return tokens


def invite(realm: Realm, token: str, name: str) -> bool:
    """Invite NAME from the party screen; True once the invite went out."""
    screen = realm.post("screen/6/1/0", token)  # the INVITE tab
    names = []
    for row in screen.split("|")[1:11]:
        text = row[2:] if row.startswith("~") else row
        if text[:1] in (">", " ") and text[1:].strip():
            names.append(text[1:].split()[0])
    if name not in names:
        return False
    status = realm.post(f"screen/7/{names.index(name)}/0", token)
    return "INVITE SENT" in status or "ALREADY" in status


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--realm", default=FINKEEP, help="realm origin (default FINKEEP)")
    parser.add_argument("--area", type=int, default=1, help="room the bots wait in (default 1, the village)")
    parser.add_argument("--invite", help="your hero's name, for ABOT to invite you")
    args = parser.parse_args()
    realm = Realm(args.realm)
    tokens = load_tokens(realm)
    print(f"Bots online in area {args.area}: {', '.join(tokens)}. Ctrl+C stops them.")
    you_invited = bot_invited = args.invite is None
    ping = {name: 0 for name, _, _ in BOTS}
    step = 0
    try:
        while True:
            for i, (name, _, _) in enumerate(BOTS):
                token = tokens[name]
                try:
                    realm.post("party/1", token)  # accept any pending invite
                    began = time.monotonic()
                    reply = realm.post(f"play/{args.area}?fight=1&b=1&n=1&k=1&p=1&f=1&l=1&m={ping[name]}", token)
                    ping[name] = min(99, round((time.monotonic() - began) * 60))  # frames, as the cartridge reports
                    if reply.startswith("RELOAD") or reply.startswith("NOCHR"):
                        realm.post(f"characters/{name}/enter", token)
                    if step % 9 == 3 + 3 * i:
                        realm.post(f"say/{random.randrange(PHRASES)}", token)
                except urllib.error.URLError as err:
                    print(f"{name}: {err}")
            if not you_invited and invite(realm, tokens["ABOT"], args.invite.upper()):
                print(f"ABOT invited {args.invite.upper()}: press ENTER at JOIN PARTY? in the game.")
                you_invited = True
            elif you_invited and not bot_invited and step % 5 == 0:
                bot_invited = invite(realm, tokens["ABOT"], "ZBOT")
            step += 1
            time.sleep(1)
    except KeyboardInterrupt:
        for name, _, _ in BOTS:
            try:
                realm.post("party/2", tokens[name])
            except urllib.error.URLError:
                pass
        print("Bots left the party.")


if __name__ == "__main__":
    main()
