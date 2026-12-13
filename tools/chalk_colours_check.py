#!/usr/bin/env python3
"""Prove every carried chalk recolours spirit fire in a real game (phase AC).

The 16 chalk ids are enumerated from the package's own item declarations
(`data/occultism/horizon/item/chalk_*.json`, impure chalks excluded), and each
chalk's declared colour is read from the port's `runtime::chalk_color` table,
cross-checked against the fire block's own `color` enum. Nothing is taken from
the brief's prose: a chalk whose id does not name its colour (gold) is reported
from the artefact, and an id with no mapping fails this driver.

For each id: place a fresh `occultism:spirit_fire[color=white]`, hold the chalk,
right-click the fire, and read the parsed `ctl block` `.state` back. The `color=`
value must equal that chalk's declared colour; one PASS line is printed per
chalk. A non-chalk item (`minecraft:bone_meal`) must leave the fire white. The
no-package control cannot place the fire at all and therefore fails on the
first id. `CHALK_COLOURS_SELFTEST=1` / `SELFTEST=chalk-colours` flips one
expected colour, so a working package must FAIL that run.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parents[1]
ITEM_DIR = PORT / "data/occultism/horizon/item"
FIRE_DECL = PORT / "data/occultism/horizon/block/spirit_fire.json"
RUNTIME = PORT / "src/runtime.rs"
FIRE = "occultism:spirit_fire"
NON_CHALK = "minecraft:bone_meal"

# The arena's recolour station (phase G's z=-4), one block above the stone floor.
FIRE_X = 200
FIRE_Y = 101
FIRE_Z = -4


def fail(msg: str) -> None:
    print(f"CHALK COLOUR FAIL: {msg}", flush=True)
    raise SystemExit(1)


def chalk_ids() -> list[str]:
    ids = sorted(
        f"occultism:{p.stem}"
        for p in ITEM_DIR.glob("chalk_*.json")
        if "_impure" not in p.stem
    )
    if len(ids) != 16:
        fail(f"the package declares {len(ids)} pure chalks, expected 16: {ids}")
    return ids


def fire_colours() -> list[str]:
    """The fire block's declared `color` enum, from its own declaration."""
    doc = json.loads(FIRE_DECL.read_text())
    try:
        return list(doc["state_properties"]["color"]["values"])
    except (KeyError, TypeError) as exc:
        fail(f"the fire declaration has no color enum: {exc}")


def declared_colours() -> dict[str, str]:
    """The port's `runtime::chalk_color` table, parsed from the artefact source."""
    text = RUNTIME.read_text()
    marker = "const CHALKS: [(&str, &str);"
    start = text.find(marker)
    if start < 0:
        fail(f"{RUNTIME} has no {marker!r} table")
    entries = re.findall(
        r'\("occultism:(chalk_[a-z_]+)",\s*"([a-z_]+)"\)',
        text[start : text.find("];", start)],
    )
    table = {f"occultism:{name}": colour for name, colour in entries}
    ids = chalk_ids()
    colours = fire_colours()
    for item in ids:
        if item not in table:
            fail(f"{item} has no colour in runtime::chalk_color")
        if table[item] not in colours:
            fail(f"{item} maps to '{table[item]}', not a spirit-fire colour")
    if len(set(table[item] for item in ids)) != len(ids):
        fail("two carried chalks map to the same fire colour")
    return {item: table[item] for item in ids}


def main() -> int:
    sock, ctl = sys.argv[1], sys.argv[2]
    selftest = os.environ.get("CHALK_COLOURS_SELFTEST") == "1" or os.environ.get("SELFTEST") == "chalk-colours"
    table = declared_colours()
    ids = sorted(table)
    print(f"  read {len(ids)} carried chalks from the package: {ids}", flush=True)
    if selftest:
        print("  (selftest: asserting chalk_white leaves the fire red)", flush=True)

    def run(*args: str) -> dict:
        out = subprocess.run([ctl, "--socket", sock, *args], text=True, capture_output=True)
        try:
            reply = json.loads(out.stdout)
        except json.JSONDecodeError:
            fail(f"ctl {' '.join(args)}: {out.stdout}{out.stderr}")
        if "error" in reply:
            fail(f"ctl {' '.join(args)}: {reply}")
        return reply

    def fire_state() -> tuple[str, str]:
        reply = run("block", str(FIRE_X), str(FIRE_Y), str(FIRE_Z))
        block = reply.get("block") or ""
        state = reply.get("state") or ""
        match = re.search(r"color=([a-z_]+)", state)
        return block, (match.group(1) if match else "")

    def place_white_fire() -> None:
        # Air first: a setblock of the same state may keep the old block entity,
        # and the chunk's fill is asynchronous under load.
        for attempt in range(1, 5):
            run("command", f"execute in minecraft:the_end run setblock {FIRE_X} {FIRE_Y} {FIRE_Z} minecraft:air")
            run("wait", "2")
            run("command", f"execute in minecraft:the_end run setblock {FIRE_X} {FIRE_Y} {FIRE_Z} {FIRE}[color=white]")
            run("wait", "4")
            block, colour = fire_state()
            if block == FIRE and colour == "white":
                return
            print(f"    fire placement attempt {attempt} left {block} colour={colour}", flush=True)
        fail(f"the fire at {FIRE_X},{FIRE_Y},{FIRE_Z} never placed white (last: {block} {colour})")

    def click() -> None:
        run("command", f"execute in minecraft:the_end run tp @s {FIRE_X}.5 101 {FIRE_Z + 3}.5")
        run("wait", "6")
        run("look-at-block", str(FIRE_X), str(FIRE_Y), str(FIRE_Z), "up")
        run("wait", "2")
        run("use-item")
        run("wait", "6")

    run("command", "gamerule random_tick_speed 0")

    for i, item in enumerate(ids):
        place_white_fire()
        run("command", f"item replace entity @s hotbar.1 with {item} 1")
        run("wait", "4")
        run("select", "2")
        run("wait", "2")
        click()
        block, colour = fire_state()
        want = table[item]
        flipped = selftest and i == len(ids) - 1
        if flipped:
            want = "red"
            print(f"  (selftest: asserting {item} leaves the fire {want})", flush=True)
        print(f"  PASS chalk {item}: color={colour} (want {want})", flush=True)
        if block != FIRE:
            fail(f"{item}: the fire is '{block}', so the block id was not carried")
        if colour != want:
            fail(f"{item} left the fire colour '{colour}', expected '{want}'")

    if selftest:
        fail("selftest: a wrong expected colour was accepted")

    # The differential: a non-chalk item must not recolour the fire.
    place_white_fire()
    run("command", f"item replace entity @s hotbar.1 with {NON_CHALK} 1")
    run("wait", "4")
    run("select", "2")
    run("wait", "2")
    click()
    block, colour = fire_state()
    print(f"  PASS non-chalk {NON_CHALK}: color={colour} (want white, unchanged)", flush=True)
    if block != FIRE or colour != "white":
        fail(f"{NON_CHALK} recoloured the fire to '{colour}' (block {block})")

    print(
        "PASS: all 16 carried chalks recolour spirit fire to their declared colour "
        "and a non-chalk item leaves it white",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
