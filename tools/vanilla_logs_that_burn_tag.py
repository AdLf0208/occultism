#!/usr/bin/env python3
"""Prove the `minecraft:logs_that_burn` item-tag cross-reference in a real furnace.

Called by `tools/e2e.sh` (phase AJ) with the open game's control socket and a
furnace position in the End arena.

The rule under test: the jar's `data/minecraft/tags/item/logs_that_burn.json`
lists the six otherwood log-family ids explicitly, and vanilla's charcoal
recipe (`data/minecraft/recipe/charcoal.json`) reads the tag as its ingredient:

    {"type": "minecraft:smelting", "ingredient": "#minecraft:logs_that_burn", ...}

What is proven, in this order:

1. one `minecraft:oak_log` + one coal smelts into exactly one
   `minecraft:charcoal` and the input slot is empty - the recipe is live in
   this game build, so a later empty result is about tag membership (control);
2. one `occultism:otherworld_log` + one coal smelts into exactly one
   `minecraft:charcoal` and the input is gone - this is the tag's membership
   (it makes nothing without the port's `logs_that_burn.json`);
3. one `minecraft:dirt` + one coal makes nothing and keeps the dirt -
   a near miss that is not a log, so the positive is the tag and not "any
   item burns".

Exit 1 with the observed state on the first mismatch.
"""
from __future__ import annotations

import json
import subprocess
import sys

FURNACE = "minecraft:furnace"
CHARCOAL = "minecraft:charcoal"
COAL = "minecraft:coal"


def main() -> int:
    sock, ctl, x, y, z = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]

    def run(*args: str) -> dict:
        out = subprocess.run([ctl, "--socket", sock, *args], text=True, capture_output=True)
        try:
            return json.loads(out.stdout)
        except json.JSONDecodeError:
            raise SystemExit(f"LOGS BURN FAIL: ctl {' '.join(args)}: {out.stdout}{out.stderr}")

    def wait(ticks: int = 4) -> None:
        run("wait", str(ticks))

    def set_furnace() -> None:
        # Air first: a setblock of the same state keeps the old block entity.
        run("command", f"execute in minecraft:the_end run setblock {x} {y} {z} minecraft:air")
        wait(2)
        run("command", f"execute in minecraft:the_end run setblock {x} {y} {z} {FURNACE}")
        wait(4)

    def add(item: str) -> None:
        run("container", x, y, z, item, "1")

    def slots() -> list[dict]:
        return run("container", x, y, z).get("slots") or []

    def cook(input_item: str) -> tuple[dict | None, dict | None]:
        """Insert one input + one coal, wait out the 200-tick cook, read back (input, output)."""
        set_furnace()
        add(input_item)
        add(COAL)
        wait(240)
        got = slots()
        in_slot = got[0] if len(got) > 0 else None
        out_slot = got[2] if len(got) > 2 else None
        return in_slot, out_slot

    def expect_cooked(input_item: str, what: str) -> None:
        in_slot, out_slot = cook(input_item)
        got = (out_slot or {}).get("item")
        got_count = (out_slot or {}).get("count")
        print(
            f"  {what}: input={input_item} + coal -> output={got} x{got_count}, "
            f"input slot left={(in_slot or {}).get('item')}",
            flush=True,
        )
        if got != CHARCOAL or got_count != 1:
            raise SystemExit(f"LOGS BURN FAIL: {what} made {got} x{got_count}, expected {CHARCOAL} x1")
        if in_slot is not None:
            raise SystemExit(f"LOGS BURN FAIL: {what} kept its input: {in_slot}")

    def expect_idle(input_item: str, what: str) -> None:
        in_slot, out_slot = cook(input_item)
        print(
            f"  {what}: input={input_item} + coal -> output={(out_slot or {}).get('item')}, "
            f"input slot left={(in_slot or {}).get('item')}",
            flush=True,
        )
        if out_slot is not None:
            raise SystemExit(f"LOGS BURN FAIL: {what} made {out_slot}, expected nothing")
        if (in_slot or {}).get("item") != input_item:
            raise SystemExit(f"LOGS BURN FAIL: {what} lost its input: {in_slot}")

    # 1. The control: a vanilla log is a minecraft:logs_that_burn member, so the
    #    charcoal recipe is live in this build.
    expect_cooked("minecraft:oak_log", "one oak log")
    # 2. The tag: the mod's log makes the same charcoal, which is the port's
    #    logs_that_burn entry doing the work.
    expect_cooked("occultism:otherworld_log", "one otherworld log")
    # 3. The near miss: dirt is not a log and does not smelt into charcoal.
    expect_idle("minecraft:dirt", "one dirt")

    set_furnace()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
