#!/usr/bin/env python3
"""Prove the `minecraft:saplings` block-tag cross-reference by washing saplings.

Called by `tools/e2e.sh` (phase AL) with the open game's control socket and one
probe position in the End arena.

The rule under test: the jar's `data/minecraft/tags/block/saplings.json` adds
`#occultism:saplings/otherworld` and `#occultism:saplings/otherworld_natural` to
vanilla's `minecraft:saplings` BLOCK tag. At this pin that tag is the measurable
consumer: `minecraft:washed_away_by_fluids` references `#minecraft:saplings`,
and the fluid code asks that tag when a fluid spreads into a position
(`horizon-world/src/level/fluids.rs`: a block that can hold the fluid is
replaced by it). So flowing water washes a member block away - exactly what a
vanilla sapling does.

Round 1 (the consumer), per probe block, in a sealed two-cell vessel (a water
source beside the probe, stone walls around both cells so nothing spreads and
no probe can affect another), on dirt:

1. place it, read the exact state back;
2. set a water source in the neighbour cell, wait, read the probe back;
3. a member of `#minecraft:saplings` now reads `minecraft:water` (washed); a
   non-member keeps its block (the water cannot enter).

Probes: `occultism:otherworld_sapling[stage=0]` and
`occultism:otherworld_sapling_natural[uncovered=false]` (the two ids the mod
tags name) must wash; `minecraft:oak_sapling[stage=0]` washes too (the vanilla
positive differential); `minecraft:stone` and `occultism:otherstone` stay (the
near misses that prove the fluid replaces only tag members).

Round 2 (the wiring), with `execute if block <pos> #<tag> run say <marker>`:

- `#minecraft:saplings` matches both a mod sapling and a vanilla oak sapling;
- `#occultism:saplings/otherworld` matches only the mod saplings;
- `#occultism:saplings/otherworld_natural` matches only
  `occultism:otherworld_sapling_natural`.

`SAPLINGS_NEGATIVE=1` inverts round 1's first expectation, so a working package
must exit 1 (the counterfactual). Exit 1 with the observed state on the first
mismatch.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

# (block, washed away by flowing water once the tag is carried)
PROBES = [
    ("occultism:otherworld_sapling[stage=0]", True),
    ("occultism:otherworld_sapling_natural[uncovered=false]", True),
    ("minecraft:oak_sapling[stage=0]", True),
    ("minecraft:stone", False),
    ("occultism:otherstone", False),
]

# (placed block, tag, is it a member)
MEMBERS = [
    ("occultism:otherworld_sapling[stage=0]", "minecraft:saplings", True),
    ("occultism:otherworld_sapling[stage=0]", "occultism:saplings/otherworld", True),
    ("occultism:otherworld_sapling[stage=0]", "occultism:saplings/otherworld_natural", False),
    ("occultism:otherworld_sapling_natural[uncovered=false]", "minecraft:saplings", True),
    ("occultism:otherworld_sapling_natural[uncovered=false]", "occultism:saplings/otherworld_natural", True),
    ("minecraft:oak_sapling[stage=0]", "minecraft:saplings", True),
    ("minecraft:oak_sapling[stage=0]", "occultism:saplings/otherworld", False),
]


def main() -> int:
    sock, ctl, x, y, z = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
    negative = os.environ.get("SAPLINGS_NEGATIVE") == "1"
    # The probe cell and the water cell beside it.
    probe, water = (x, y, z), (x + 1, y, z)

    def run(*args: str) -> dict:
        out = subprocess.run([ctl, "--socket", sock, *args], text=True, capture_output=True)
        try:
            return json.loads(out.stdout)
        except json.JSONDecodeError:
            raise SystemExit(f"SAPLINGS FAIL: ctl {' '.join(args)}: {out.stdout}{out.stderr}")

    def wait(ticks: int = 3) -> None:
        run("wait", str(ticks))

    def setblock(px: int, py: int, pz: int, block: str) -> None:
        run("command", f"execute in minecraft:the_end run setblock {px} {py} {pz} {block}")

    def read(px: int, py: int, pz: int) -> str:
        return run("block", str(px), str(py), str(pz)).get("block") or ""

    def place(px: int, py: int, pz: int, block: str) -> str:
        # Air first: a setblock of the same state would keep the old block.
        setblock(px, py, pz, "minecraft:air")
        wait(2)
        setblock(px, py, pz, block)
        wait(3)
        got = read(px, py, pz)
        # The readback omits properties at their default value (a placed
        # `[stage=0]` reads back as the bare id), so the id is what is compared.
        if got.split("[")[0] != block.split("[")[0]:
            raise SystemExit(f"SAPLINGS FAIL: setblock {block} read back '{got}' at {px} {py} {pz}")
        return got

    def member(px: int, py: int, pz: int, tag: str, marker: str) -> bool:
        reply = run("command", f"execute if block {px} {py} {pz} #{tag} run say {marker}")
        return marker in json.dumps(reply)

    # The sealed vessel: dirt under the probe (a sapling's survival rule), stone
    # around both cells (including above the water) so no fluid can spread and
    # no probe can contaminate the next one.
    px, py, pz = probe
    wx, wy, wz = water
    setblock(px, py - 1, pz, "minecraft:dirt")
    for cell in (
        (px - 1, py, pz), (px + 2, py, pz),
        (px, py, pz - 1), (px, py, pz + 1),
        (wx, wy, wz - 1), (wx, wy, wz + 1), (wx, wy + 1, wz),
    ):
        setblock(*cell, "minecraft:stone")
    wait(3)

    washed = 0
    for index, (block, expect_washed) in enumerate(PROBES):
        place(*probe, block)
        setblock(*water, "minecraft:water")
        wait(10)
        got = read(*probe)
        is_water = got.startswith("minecraft:water")
        kept = got.split("[")[0] == block.split("[")[0]
        if not is_water and not kept:
            raise SystemExit(f"SAPLINGS FAIL: the probe at {probe} reads '{got}' after water")
        want = expect_washed
        if negative and index == 0:
            want = not want  # the counterfactual: this leg must fail
            print(
                "  (selftest: must fail) the first probe is expected NOT to be washed away",
                flush=True,
            )
        print(
            f"  {block} beside water: reads '{got}' "
            f"({'washed away' if is_water else 'kept'}; expected "
            f"{'washed away' if want else 'kept'})",
            flush=True,
        )
        if is_water != want:
            raise SystemExit(
                f"SAPLINGS FAIL: {block} beside water reads '{got}', expected "
                f"{'minecraft:water (washed)' if want else 'the block kept'}"
            )
        if is_water:
            washed += 1
        setblock(*probe, "minecraft:air")
        setblock(*water, "minecraft:air")
        wait(2)
    if washed != 3:
        raise SystemExit(f"SAPLINGS FAIL: {washed} of the five probes washed, expected exactly 3")

    for index, (block, tag, want) in enumerate(MEMBERS):
        place(*probe, block)
        marker = f"SAPLINGS_{index}"
        got = member(*probe, tag, marker)
        print(f"  {block} in #{tag}: {'matched' if got else 'not matched'}", flush=True)
        if got != want:
            raise SystemExit(
                f"SAPLINGS FAIL: {block} in #{tag} "
                f"{'matched' if got else 'did not match'}, expected "
                f"{'a match' if want else 'no match'}"
            )
        setblock(*probe, "minecraft:air")
        wait(2)

    print(
        "  the two mod saplings (and oak) are washed away by flowing water; "
        "stone and otherstone are kept; minecraft:saplings matches mod and "
        "vanilla saplings while the mod tags name only the mod's",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
