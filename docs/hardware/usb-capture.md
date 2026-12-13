# Hardware capture guide

The offline record stops where the image stops. The next useful evidence is the
real phone↔head-unit link, not another static trace.

Try the cheapest observation first.

## 1. Phone-side Android Auto log (no extra hardware)

On the phone, enable developer options and USB debugging, connect to the head
unit, and capture `adb logcat` while the source is missing. Look for:

- whether Android Auto detected the head unit at all;
- whether the phone entered AOA accessory mode;
- whether it received `START` and re-enumerated;
- the disconnect or rejection reason.

This can answer "did the phone ever see a valid car?" even when no source
appears. It does not show the USB bytes.

## 2. Passive USB 2.0 HS capture

A passive inline analyzer is the right tool for the wire. The
[ataradov/usb-sniffer](https://github.com/ataradov/usb-sniffer) is a real
LS/FS/HS analyzer, not a proxy:

- CY7C68013A MCU, LCMXO2-2000HC FPGA, USB3343 high-speed PHY;
- passive DP/DM/VBUS tap, PcapNG output decoded by Wireshark 4.x;
- BOM under $50; the MCU and FPGA are programmed over USB.

It sees both directions of the real link without changing timing, which is
exactly what the current ambiguity needs.

### What to capture

1. Phone attach and descriptor exchange.
2. AOA `GET_PROTOCOL` (`0xC0`/`0x33`) and the reply.
3. Accessory strings and `START` (`0x40`/`0x35`).
4. Re-enumeration as `18D1:2Dxx` with FF/FF bulk endpoints.
5. Any AA bulk traffic after state 4, or the point where it stops.

Compare the capture with the offline chain in
[../status.md](../status.md): host init → state 1 → strings/`START` → state 2 →
state 4 → registry/engine. The first missing or rejected message is the stage to
investigate.

### Build caveats

| Caveat | Check |
|---|---|
| Soldering | USB3343/FX2LP are QFN, FPGA is TQFP; this is not a beginner build |
| FX2LP sourcing | Buy from a reputable distributor; marketplace parts are often fake |
| FPGA speed grade | LCMXO2-2000HC grade 5 or 6; grade 4 may fail timing |
| VBUS | Confirm the tap passes the head unit's 5 V and the phone's current |
| Signal integrity | Keep the inline path short; the tap adds a stub |
| Throughput | HS to the PC is roughly 40 MB/s practical; negotiation is easy, sustained video may drop |
| Passive only | It cannot emulate or inject; active tests still need a proxy |

A marginal tap can cause the enumeration failures you are trying to observe.
Validate it first on a known-good phone↔PC link.

## 3. Alternatives

- **Raspberry Pi 4 proxy / USB gadget:** can emulate or inject, but is not a
  passive observation of the real link.
- **Beagle USB 2.0 analyzer or Total Phase / LUNA:** more expensive, better
  sustained capture and triggering if available.
- **Head-unit service or UART logs:** useful if the unit exposes them; do not
  flash anything to get them.

## 4. Decision rule

Do not patch stock until device-side evidence identifies the first failing
stage. Then compare clean stock and the smallest candidate on identical inputs,
including attach → ready → select → project → unplug → reconnect and the
CarPlay/USB controls.

A capture is evidence, not a fix. Keep it as a separate track; do not feed it
into an offline fixture as if it were stock reachability.
