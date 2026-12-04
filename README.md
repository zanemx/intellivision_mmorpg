# Intellivision MMORPG

A homebrew MMORPG experiment for the original Intellivision. Use the arrow
keys or controller disc to move your hero. Up to 15 players share the black
playfield. Each active player has a distinct color that everyone sees.
FastAPI saves each step in SQLite and restores your position on the next launch.

## Run the client

1. In terminal 1, start FastAPI using [server/README.md](server/README.md).
   Leave it running at `127.0.0.1:8000`.
2. In terminal 2, from the repo root, verify the server and start the client:

   ```sh
   curl -fsS http://127.0.0.1:8000/healthz && ./client/run.sh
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
Positions live in the server's SQLite database. Use the same profile and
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

The [FastAPI server](server/README.md) exposes a health check, player
registration, a launch counter and per-player position reads and writes.
Its shared room assigns one of the 15 foreground colors to each active profile.

## Starting this project with Claude

Open Claude Code in the repo and paste:

> Read the root, server, and client READMEs. Start or reuse the FastAPI
> server on 127.0.0.1:8000 and verify GET /healthz returns status ok.
> Keep the server running in its own terminal. Then, from the repo root,
> launch ./client/run.sh on my desktop in a second terminal. Verify the
> avatar is visible, if observable.
> Use GET /launch-count to verify the count without incrementing it.
> If you cannot open a desktop window, give me the exact terminal command.
> Don't install missing tools or change source unless I ask.

The only launcher is `client/run.sh`. The ROM source is in `client/source/`;
the mini firmware, source, and license are in `client/bios/`.
