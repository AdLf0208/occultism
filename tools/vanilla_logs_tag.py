#!/usr/bin/env python3
"""Prove the `minecraft:logs` item-tag cross-reference in a real crafting table.

Called by `tools/e2e.sh` (phase AI) with the open game's control socket and the
table's position. The harness opens a crafting table as a screen whose 3x3 grid
is slots 100..108 (row-major) and whose result is 200.

The rule under test: the jar's `data/minecraft/tags/item/logs.json` adds
`#occultism:otherworld_logs` to vanilla's `minecraft:logs`, so the mod's logs
are valid wherever vanilla reads that tag. The observable vanilla consumer is
the campfire recipe (`data/minecraft/recipe/campfire.json`):

    " S "
    "SCS"      S = minecraft:stick, C = #minecraft:coals, L = #minecraft:logs
    "LLL"

What is proven, in this order:

1. three `minecraft:oak_log` make one campfire - the recipe is live in this
   game build, so a later empty result is about tag membership, not a missing
   recipe (the control);
2. three `occultism:otherworld_log` make one campfire and every ingredient is
   consumed - this is the tag's membership (it makes nothing without the port's
   `logs.json`);
3. three `minecraft:oak_planks` in the log cells make nothing - a near miss that
   is not a log, so the positive is the tag and not "any item in those cells".

Exit 1 with the observed state on the first mismatch.
"""
from __future__ import annotations

import json
import subprocess
import sys

GRID = list(range(100, 109))
RESULT = 200
CAMPFIRE = "minecraft:campfire"
# The campfire pattern, row-major: " S " / "SCS" / "LLL".
STICKS = [GRID[1], GRID[3], GRID[5]]
COAL = [GRID[4]]
LOGS = [GRID[6], GRID[7], GRID[8]]


def main() -> int:
    sock, ctl, x, y, z = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]

    def run(*args: str) -> dict:
        out = subprocess.run([ctl, "--socket", sock, *args], text=True, capture_output=True)
        try:
            return json.loads(out.stdout)
        except json.JSONDecodeError:
            raise SystemExit(f"LOGS TAG FAIL: ctl {' '.join(args)}: {out.stdout}{out.stderr}")

    def wait(ticks: int = 4) -> None:
        run("wait", str(ticks))

    def slots() -> list[dict]:
        screen = run("screen")
        if "slots" not in screen:
            raise SystemExit(f"LOGS TAG FAIL: no menu is open: {screen}")
        return screen["slots"]

    def slot_of(number: int) -> dict:
        found = [s for s in slots() if s["slot"] == number]
        return found[0] if found else {}

    def item_of(number: int) -> str | None:
        return slot_of(number).get("item") or None

    def count_of(number: int) -> int:
        return int(slot_of(number).get("count") or 0)

    def in_inventory(item: str) -> int:
        return int(run("inventory")["counts"].get(item, 0))

    def inventory() -> str:
        return json.dumps(run("inventory")["counts"], sort_keys=True)

    def find(item: str) -> int:
        for slot in slots():
            if slot.get("item") == item:
                return int(slot["slot"])
        raise SystemExit(
            f"LOGS TAG FAIL: missing ingredient {item} in the open screen (inventory: {inventory()})"
        )

    def place(item: str, targets: list[int]) -> None:
        """Pick the item up, put one in each target, put the rest back."""
        source = find(item)
        run("click-slot", str(source))
        wait(1)
        for target in targets:
            run("click-slot", str(target), "right")
            wait(1)
        run("click-slot", str(source))
        wait(1)

    def close_table() -> None:
        try:
            run("close")
        except SystemExit:
            pass
        wait(2)

    def reset_table() -> None:
        close_table()
        run("setblock", x, y, z, "minecraft:air")
        run("setblock", x, y, z, "minecraft:crafting_table")
        wait(2)
        run("command", f"tp @s {float(x) + 0.5} {y} {float(z) + 3.5}")
        wait(3)
        run("interact", x, y, z)
        wait(5)
        if not slots():
            raise SystemExit("LOGS TAG FAIL: the crafting table did not open")

    def fresh_inventory() -> None:
        run("command", "clear @s")
        run("command", "kill @e[type=minecraft:item]")
        wait(3)

    def give(item: str, count: int) -> None:
        run("give", item, str(count))

    def expect_result(want: str | None, what: str) -> None:
        got = item_of(RESULT)
        got_count = count_of(RESULT)
        if want is None:
            if got is not None:
                raise SystemExit(f"LOGS TAG FAIL: {what} made {got} x{got_count}, expected nothing")
            print(f"  {what}: the result slot stayed empty")
            return
        if got != want or got_count != 1:
            raise SystemExit(f"LOGS TAG FAIL: {what} made {got} x{got_count}, expected {want} x1")
        print(f"  {what}: the result slot reads {got} x{got_count}")

    def take_result(what: str) -> None:
        run("click-slot", str(RESULT))
        wait(1)
        run("click-slot", "0")
        wait(2)
        print(f"  {what}: taken into the hotbar (inventory {inventory()})")

    def expect_consumed(items: dict[str, int], what: str) -> None:
        for item, left in items.items():
            got = in_inventory(item)
            if got != left:
                raise SystemExit(
                    f"LOGS TAG FAIL: {what} left {got} {item}, expected {left} "
                    f"(inventory {inventory()})"
                )
        print(f"  {what}: every ingredient was consumed ({inventory()})")

    def campfire_grid(log: str) -> None:
        close_table()
        fresh_inventory()
        give("minecraft:stick", 3)
        give("minecraft:coal", 1)
        give(log, 3)
        wait(3)
        reset_table()
        place("minecraft:stick", STICKS)
        place("minecraft:coal", COAL)
        place(log, LOGS)

    # Survival: the creative grid is endless and would hide a consumption bug.
    run("command", "gamemode survival @s")
    for _ in range(40):
        if str(run("status")["server"].get("game_mode")) == "0":
            break
        wait(1)
    else:
        raise SystemExit("LOGS TAG FAIL: the tag phase needs a survival player")
    print(f"  survival, table at {x},{y},{z}")

    # 1. The control: a vanilla log is a minecraft:logs member, so the recipe is
    #    live in this build.
    campfire_grid("minecraft:oak_log")
    expect_result(CAMPFIRE, "three oak logs")
    take_result("the oak campfire")
    expect_consumed({"minecraft:oak_log": 0, "minecraft:stick": 0, "minecraft:coal": 0}, "the oak grid")

    # 2. The tag: the mod's log makes the same campfire, which is the port's
    #    minecraft:logs entry doing the work.
    campfire_grid("occultism:otherworld_log")
    expect_result(CAMPFIRE, "three otherworld logs")
    take_result("the otherworld campfire")
    expect_consumed(
        {"occultism:otherworld_log": 0, "minecraft:stick": 0, "minecraft:coal": 0},
        "the otherworld grid",
    )
    if in_inventory(CAMPFIRE) != 1:
        raise SystemExit(f"LOGS TAG FAIL: the crafted campfire is not in the inventory ({inventory()})")

    # 3. The near miss: a plank is not a log.
    campfire_grid("minecraft:oak_planks")
    expect_result(None, "three oak planks")

    close_table()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
