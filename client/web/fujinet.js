// A FujiNet adapter for the web build of jzIntv: just the commands the
// Paralellia cartridge sends.
//
// The emulator hands each mailbox transaction to Module.fujinetRequest()
// and waits (the cartridge polls the mailbox handshake, as on real
// hardware) until this file calls Module._fujinet_web_reply().
//
//   $70 FujiNet device: app keys, kept in this browser's localStorage.
//     $DC open (creator lo, creator hi, app, key, mode 0 read / 1 write)
//     $DD read -> length (2 bytes, little-endian) then the key's bytes
//     $DE write the key, $DB close
//   $71 network device: one HTTP POST at a time to this page's own realm.
//     $4F open "N:<origin><path>"; $4D channel mode; $57 write the body;
//     $4D (0, 0) sends the request; $53 status -> bytes waiting (2 bytes),
//     connected, error (1 = OK); $52 read; $43 close
//
// The realm serves this page, so requests go to the page's own origin: the
// origin the cartridge asks for (its key $02) is replaced by location.origin.
"use strict";

(function () {
  const ACK = 1, NAK = 0;
  const KEY_PREFIX = "paralellia.fujinet.";
  const creatorKey = (b) => KEY_PREFIX + [b[1], b[0], b[2], b[3]]
    .map((v) => v.toString(16).padStart(2, "0")).join("");

  let openKey = null;      // { name, mode }
  let net = null;          // { path, body: [], reply: Uint8Array|null, pos, error }

  function reply(ack, bytes) {
    const data = bytes || new Uint8Array(0);
    const ptr = Module._malloc(Math.max(1, data.length));
    Module.HEAPU8.set(data, ptr);
    Module._fujinet_web_reply(ack, ptr, data.length);
    Module._free(ptr);
  }

  // The server origin the cartridge reads before registering (key 494d0102)
  // must be the page's own, so a fresh browser starts on this realm.
  function originKey() {
    return new TextEncoder().encode(location.origin);
  }

  function readKey(name) {
    if (name === KEY_PREFIX + "494d0102") return originKey();
    const text = localStorage.getItem(name);
    return text === null ? new Uint8Array(0) : new TextEncoder().encode(text);
  }

  function fujiDevice(command, payload) {
    switch (command) {
      case 0xDC:   // open app key
        openKey = { name: creatorKey(payload), mode: payload[4] };
        return reply(ACK);
      case 0xDD: { // read app key
        if (!openKey) return reply(NAK);
        const data = readKey(openKey.name);
        const out = new Uint8Array(data.length + 2);
        out[0] = data.length & 255;
        out[1] = data.length >> 8;
        out.set(data, 2);
        return reply(ACK, out);
      }
      case 0xDE:   // write app key
        if (!openKey || openKey.mode !== 1) return reply(NAK);
        localStorage.setItem(openKey.name, new TextDecoder().decode(payload));
        return reply(ACK);
      case 0xDB:   // close app key
        openKey = null;
        return reply(ACK);
      default:
        return reply(NAK);
    }
  }

  async function send(request) {
    try {
      const response = await fetch(request.path, {
        method: "POST",
        body: new Uint8Array(request.body),
        headers: { "Content-Type": "application/octet-stream" },
        cache: "no-store",
      });
      request.reply = new Uint8Array(await response.arrayBuffer());
      request.error = response.ok ? 1 : 144;   // 144: the server said no
    } catch (e) {
      request.reply = new Uint8Array(0);
      request.error = 207;                      // 207: no answer
    }
  }

  function networkDevice(command, params, payload) {
    switch (command) {
      case 0x4F: { // open "N:http://host:port/v1/..."
        const url = new TextDecoder().decode(payload).replace(/^N:/i, "");
        let path;
        try { path = new URL(url).pathname + new URL(url).search; }
        catch (e) { return reply(NAK); }
        net = { path, body: [], reply: null, pos: 0, error: 1 };
        return reply(ACK);
      }
      case 0x4D:   // channel mode; (0, 0) after the body sends the request
        if (!net) return reply(NAK);
        if (params[1] === 0 && net.reply === null) {
          send(net).then(() => reply(ACK));
          return;
        }
        return reply(ACK);
      case 0x57:   // write body
        if (!net) return reply(NAK);
        net.body.push(...payload);
        return reply(ACK);
      case 0x53: { // status
        if (!net || net.reply === null) return reply(NAK);
        const waiting = net.reply.length - net.pos;
        return reply(ACK, new Uint8Array([waiting & 255, waiting >> 8, 1, net.error]));
      }
      case 0x52: { // read
        if (!net || net.reply === null) return reply(NAK);
        const chunk = net.reply.slice(net.pos, net.pos + params[0]);
        net.pos += chunk.length;
        return reply(ACK, chunk);
      }
      case 0x43:   // close
        net = null;
        return reply(ACK);
      default:
        return reply(NAK);
    }
  }

  window.Module = window.Module || {};
  Module.fujinetRequest = function (device, command, params, payload) {
    if (device === 0x70) return fujiDevice(command, payload);
    if (device === 0x71) return networkDevice(command, params, payload);
    return reply(NAK);
  };
})();
