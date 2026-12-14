#!/usr/bin/env python3
"""Craft the `stripped_otherworld_wood` recipe at a real table (0.2.22, phase AF).

Called by `tools/e2e.sh` with the open game's control socket and the crafting
table's position. The harness opens a real table whose 3x3 grid is slots
100..108 (row-major) and whose result is 200; the player's own slots keep
their inventory numbers.

The jar grid (`recipe/crafting/stripped_otherworld_wood.json`): four
`occultism:stripped_otherworld_log` in a 2x2 (`oo`/`oo`) make THREE
`occultism:stripped_otherworld_wood` (the jar's result count is 3).

What is proven:

1. the 2x2 grid, filled exactly as the recipe declares, makes exactly three
   stripped otherworld wood, taken into the inventory; every ingredient is
   consumed and the grid is emptied;
2. three stripped logs (one cell short) make nothing;
3. `STRIPPED_SELFTEST=1` asserts the grid makes one (the brief's shorthand
   count), so a working package must FAIL this run (its `EXIT:1` is the
   fail-capability proof).

The result is read from slot 200 of the open table screen. The player is in
survival, so ingredient consumption is vanilla's rule.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

GRID = list(range(100, 109))
RESULT = 200
LOG = "occultism:stripped_otherworld_log"
RESULT_ID = "occultism:stripped_otherworld_wood"
CELLS = [GRID[0], GRID[1], GRID[3], GRID[4]]


def main() -> int:
    sock, ctl = sys.argv[1], sys.argv[2]
    x, y, z = int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
    selftest = os.environ.get("STRIPPED_SELFTEST") == "1"

    def run(*args: str) -> dict:
        out = subprocess.run([ctl, "--socket", sock, *args], text=True, capture_output=True)
        try:
            return json.loads(out.stdout)
        except json.JSONDecodeError:
            raise SystemExit(f"STRIPPED FAIL: ctl {' '.join(args)}: {out.stdout}{out.stderr}")

    def raw(*args: str) -> tuple[int, str, str]:
        out = subprocess.run([ctl, "--socket", sock, *args], text=True, capture_output=True)
        return out.returncode, out.stdout, out.stderr

    def wait(ticks: int = 4) -> None:
        run("wait", str(ticks))

    def screen_slots() -> list[dict]:
        screen = run("screen")
        if "slots" not in screen:
            raise SystemExit(f"STRIPPED FAIL: no menu is open: {screen}")
        return screen["slots"]

    def require_table() -> None:
        numbers = {int(slot["slot"]) for slot in screen_slots()}
        missing = [n for n in (*GRID, RESULT) if n not in numbers]
        if missing:
            raise SystemExit(
                f"STRIPPED FAIL: no crafting table screen (missing slots {missing}); "
                "the result must be read from slot 200, not from the inventory menu"
            )

    def slot_of(number: int) -> dict:
        return next((s for s in screen_slots() if s["slot"] == number), {})

    def item_of(number: int) -> str | None:
        return slot_of(number).get("item") or None

    def count_of(number: int) -> int:
        return int(slot_of(number).get("count") or 0)

    def inventory() -> str:
        return json.dumps(run("inventory")["counts"], sort_keys=True)

    def in_inventory(item: str) -> int:
        return int(run("inventory")["counts"].get(item, 0))

    def find(item: str) -> int:
        for slot in screen_slots():
            if slot.get("item") == item:
                return int(slot["slot"])
        raise SystemExit(f"STRIPPED FAIL: missing ingredient {item} ({inventory()})")

    def empty_or_same(item: str) -> int:
        free = None
        for slot in screen_slots():
            number = int(slot["slot"])
            if number > 35:
                continue
            got = slot.get("item")
            if got == item and int(slot.get("count") or 0) < 64:
                return number
            if got is None and free is None:
                free = number
        if free is None:
            raise SystemExit(f"STRIPPED FAIL: no inventory slot for {item} ({inventory()})")
        return free

    def place(cells: list[int]) -> None:
        source = find(LOG)
        run("click-slot", str(source))
        wait(1)
        for cell in cells:
            run("click-slot", str(cell), "right")
            wait(1)
        run("click-slot", str(source))
        wait(1)

    def close_table() -> None:
        raw("close")
        wait(2)

    def reset_table() -> None:
        close_table()
        run("setblock", str(x), str(y), str(z), "minecraft:air")
        run("setblock", str(x), str(y), str(z), "minecraft:crafting_table")
        wait(2)
        run("command", f"tp @s {float(x) + 0.5} {y} {float(z) + 3.5}")
        wait(3)
        run("interact", str(x), str(y), str(z))
        wait(5)
        require_table()

    def fresh_inventory() -> None:
        run("command", "clear @s")
        run("command", "kill @e[type=minecraft:item]")
        wait(3)

    def expect_result(want: str | None, count: int, what: str) -> None:
        require_table()
        got, got_count = item_of(RESULT), count_of(RESULT)
        if want is None:
            if got is not None:
                raise SystemExit(f"STRIPPED FAIL: {what} made {got} x{got_count}, expected nothing")
            print(f"  {what}: the result slot (200) stayed empty")
            return
        if got != want or got_count != count:
            raise SystemExit(f"STRIPPED FAIL: {what} made {got} x{got_count}, expected {want} x{count}")
        print(f"  {what}: the result slot (200) reads {got} x{got_count}")

    run("command", "gamemode survival @s")
    for _ in range(40):
        if str(run("status")["server"].get("game_mode")) == "0":
            break
        wait(1)
    else:
        raise SystemExit("STRIPPED FAIL: the stripped phase needs a survival player")
    print(f"  survival, table at {x},{y},{z}")

    print("== the stripped_otherworld_wood 2x2 grid ==")
    fresh_inventory()
    run("give", LOG, "4")
    wait(2)
    reset_table()
    place(CELLS)
    if selftest:
        print("  (selftest: asserting the grid makes one stripped wood instead of three)")
        expect_result(RESULT_ID, 1, "selftest: the 2x2 stripped-log grid")
        return 0
    expect_result(RESULT_ID, 3, "the 2x2 stripped-log grid")
    target = empty_or_same(RESULT_ID)
    run("click-slot", str(RESULT))
    wait(1)
    run("click-slot", str(target))
    wait(2)
    print(f"  the stripped wood: taken into slot {target} (inventory {inventory()})")
    if in_inventory(LOG) != 0:
        raise SystemExit(
            f"STRIPPED FAIL: the recipe left {in_inventory(LOG)} {LOG}, expected 0 (inventory {inventory()})"
        )
    print(f"  the 2x2 recipe: every ingredient was consumed ({inventory()})")
    if in_inventory(RESULT_ID) != 3:
        raise SystemExit(f"STRIPPED FAIL: expected 3 {RESULT_ID} in inventory ({inventory()})")
    for number in GRID:
        got = item_of(number)
        if got is not None:
            raise SystemExit(f"STRIPPED FAIL: the recipe left {got} in grid slot {number}")
    print("  the 2x2 recipe: the grid is empty")

    print("== three stripped logs: one cell short ==")
    close_table()
    fresh_inventory()
    run("give", LOG, "3")
    wait(2)
    reset_table()
    place(CELLS[:3])
    expect_result(None, 0, "three stripped logs in the 2x2")
    close_table()
    return 0


if __name__ == "__main__":
    sys.exit(main())
