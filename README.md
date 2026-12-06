# Intellivision MMORPG

**Paralellia**: a homebrew MMORPG for the original Intellivision, played
online through FujiNet. Heroes start in the training grounds outside
Finkeep Castle, in the Kingdom of the Crimson Forest.

The ROM boots to a title screen, asks the server for its list of realms
("find a server"), connects, and has you create a hero (name, gender,
race, class and specialization) or pick your existing one. You then walk
the training grounds with everyone else on that realm. Up to 15 players
share the map, each in a distinct color with a class sprite (paladin,
priest or mage). The server saves every step in PostgreSQL, blocks walls,
and restores your position on the next launch.

On a Mac, launch with `python3 client/play.py` instead of `run.sh` (setup
in [client/README.md](client/README.md)). In the emulator, the arrow keys
are the controller disc and Right Shift is the action button. Menus use the disc and the button only.

How the client and server talk is documented in
[docs/PROTOCOL.md](docs/PROTOCOL.md). Maps are plain text files in
[maps/](maps/README.md).

## Run the client

If you pull an update while playing, ask Claude to restart the running game
servers and ROM windows with the same profiles. The [pull instructions](CLAUDE.md#when-caleb-pulls-the-repo)
also apply when you ran the pull yourself.

1. In terminal 1, start FastAPI using [server/README.md](server/README.md).
   Leave it running at `127.0.0.1:8000`.
2. In terminal 2, from the repo root, verify the server and start the client:

   ```sh
   curl -fsS http://127.0.0.1:8000/readyz && ./client/run.sh
   ```

The client launcher starts FujiNet (the network adapter), not FastAPI.
Closing the emulator stops only the adapter it started. Use
`./client/run.sh -f1` for fullscreen. The prebuilt ROM and mini firmware
are bundled.

On a new machine, follow [the one-time Linux setup](client/README.md) to install
the FujiNet-enabled emulator and backend. Plain jzIntv does not support FujiNet.

After the ROM joins, your hero appears in the color and position supplied by
the server. A full room displays a retry message until a place opens.
If the server disconnects, the avatar holds its place and retries the pending
step until the server confirms it.

## Try three players on one computer

With FastAPI running, use one terminal per client. If the default client is
already open, start with Caleb.

| Local player | Launch command |
| --- | --- |
| Your default profile | `./client/run.sh` |
| Caleb | `./client/run.sh --profile caleb` |
| Robert | `./client/run.sh --profile robert` |

Focus a window and use the arrow keys. A hero keeps the same color on every
screen, whichever window you control. Closing a window frees its place in
about ten seconds. Run the same command to return to the saved position.
The server reuses the profile's last color when it is available.

The launcher keeps each profile's credential under
`${XDG_DATA_HOME:-~/.local/share}/intellivision-mmorpg/profiles/`.
Positions live in the server's PostgreSQL database. Use the same profile and
server address each time to resume that player.

## Play from separate computers

Start one FastAPI server bound to the host's LAN address using the
[server setup instructions](server/README.md). On each computer, run the
updated ROM against that same address. For example, if the server is at
`192.168.1.20`, launch:

```sh
./client/run.sh --server http://192.168.1.20:8000
```

Each computer can use its default profile. The server assigns each a player
ID on first launch. Up to 15 profiles can join the same room.

## Server status

The [FastAPI server](server/README.md) exposes liveness and readiness checks. The game uses
`/v1` for registration, realms, characters, the armory and room updates.
Its shared room assigns one of the 15 foreground colors to each active profile.

## Starting this project with Claude

Open Claude Code in the repo and paste:

> Read the root, server, and client READMEs. Start or reuse the FastAPI
> server on 127.0.0.1:8000 and verify GET /readyz returns status ready.
> Keep the server running in its own terminal. Then, from the repo root,
> launch ./client/run.sh on my desktop in a second terminal. Verify the
> avatar is visible, if observable.
> If you cannot open a desktop window, give me the exact terminal command.
> Don't install missing tools or change source unless I ask.

The only launcher is `client/run.sh`. The ROM source is in `client/source/`;
the mini firmware, source, and license are in `client/bios/`.
