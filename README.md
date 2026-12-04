# Intellivision MMORPG

A homebrew MMORPG experiment for the original Intellivision. The current
milestone is a connection and launch-counter test, not the game yet: the ROM connects to
FujiNet, records a launch with the local FastAPI server, and displays the
updated count from SQLite.

## Run the client

**FastAPI must already be running for the client counter to work.** Starting
the emulator does not start the FastAPI server.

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

The screen should show **FUJINET: CONNECTED**, **API: RESPONDED**, and the
**CLIENT OPENS** count. If the adapter is unavailable, the API line stays at
**NOT TESTED** and the count stays blank except for a dash. If the adapter
is connected but the API is not responding, start or fix FastAPI, then restart
the client so it attempts the startup request again.

## Server status

A minimal [FastAPI server stub](server/README.md) now runs locally and exposes
`/healthz`. Each ROM startup sends one `POST /launch-count` request through FujiNet;
FastAPI increments SQLite and returns the new count. There is no multiplayer
logic yet. The FujiNet backend is a separate network adapter.
The next milestone is one local room where two clients see each other move.

## Starting this project with Claude

Open Claude Code in the repo and paste:

> Read the root, server, and client READMEs. Start or reuse the FastAPI
> server on 127.0.0.1:8000 and verify GET /healthz returns status ok.
> Keep the server running in its own terminal. Then, from the repo root,
> launch ./client/run.sh on my desktop in a second terminal. Report the
> FujiNet and API statuses and the count displayed, if observable.
> Use GET /launch-count to verify the count without incrementing it.
> If you cannot open a desktop window, give me the exact terminal command.
> Don't install missing tools or change source unless I ask.

The only launcher is `client/run.sh`. The ROM source is in `client/source/`;
the mini firmware, source, and license are in `client/bios/`.
