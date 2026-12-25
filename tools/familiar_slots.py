#!/usr/bin/env python3
"""Equip the familiar ring into the registered Curios-shaped player slot (slice 83+).

Called by `tools/e2e.sh` with the open game's control socket. The pin's
`MenusRegistrar::inventory_slot` surface (SDK ee172b7) registers the jar's
player Curios slots as mod inventory slots shown in the survival inventory:
registration order fixes the internal slot numbers 2000..2004:
2000 = occultism:ring, 2001/2002 = occultism:hands_1/_2, 2003 = occultism:head,
2004 = occultism:belt. Each accepts only what the jar's carried
`data/curios/tags/item/<slot>.json` names, and the stack lives in the player's
journaled `occultism:familiar_slots` attachment (a mod PlaceProvider).

What is proven, in this order:

1. the open inventory screen lists the five mod slots 2000..2004 and the
   `/occultism slots` readout names all five empty;
2. the ring (`occultism:familiar_ring`) is refused by the hands slot (2001):
   `/occultism slots` still reads every slot empty and the ring stays on the
   player's cursor (parsed from `ctl screen`'s carried stack);
3. clicking the ring slot (2000) with the ring on the cursor equips it: the
   `/occultism slots` reply changes to `ring=occultism:familiar_ring x1`, and
   the vanilla inventory count of the ring drops to 0 (the differential: the
   stack left the vanilla inventory for the registered mod slot);
4. cobblestone is refused by the occupied ring slot: the ring readout stays
   `ring=occultism:familiar_ring x1` and cobblestone stays on the cursor
   (`may_place` accepts only the Curios ring tag there);
5. taking the ring out (click 2000 with an empty cursor) changes the readout
   back to empty and a click on hotbar 0 returns the ring to the vanilla
   inventory (count 0 -> 1);
6. `FAMILIAR_SELFTEST=1` inverts step 3's expectation (the readout must NOT
   show the ring) with the literal `(selftest: must fail)` marker, so a
   working package must FAIL that run.

The slash command's reply is read from the client's chat buffer with a poll
until a readout line that differs from the previous one appears, so a slow
hosted runner can never be mistaken for a refusal or a change.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

RING = "occultism:familiar_ring"
COBBLE = "minecraft:cobblestone"
SLOT_BASE = 2000
SLOTS = [SLOT_BASE + i for i in range(5)]
EMPTY_LINE = (
    "Familiar slots: ring=none, hands_1=none, hands_2=none, "
    "head=none, belt=none"
)
RING_LINE = (
    "Familiar slots: ring=occultism:familiar_ring x1, hands_1=none, "
    "hands_2=none, head=none, belt=none"
)


def main() -> int:
    sock, ctl = sys.argv[1], sys.argv[2]
    selftest = os.environ.get("FAMILIAR_SELFTEST") == "1"

    def fail(message: str) -> None:
        raise SystemExit(f"FAMILIAR FAIL: {message}")

    def raw(*args: str) -> tuple[int, str, str]:
        out = subprocess.run(
            [ctl, "--socket", sock, *args], text=True, capture_output=True
        )
        return out.returncode, out.stdout, out.stderr

    def run(*args: str) -> dict:
        code, out, err = raw(*args)
        try:
            return json.loads(out)
        except json.JSONDecodeError:
            raise SystemExit(
                f"FAMILIAR FAIL: ctl {' '.join(args)} (exit {code}): {out}{err}"
            )

    def wait(ticks: int = 4) -> None:
        run("wait", str(ticks))

    def counts() -> dict[str, int]:
        return {k: int(v) for k, v in run("inventory").get("counts", {}).items()}

    def carried_item() -> str | None:
        """The stack the client shows on the cursor of the open inventory."""
        screen = run("screen")
        carried = screen.get("carried")
        if isinstance(carried, dict):
            return carried.get("item")
        return None

    def latest_slots_line() -> str | None:
        msgs = run("messages", "12")
        lines = [
            str(line).strip()
            for line in msgs.get("chat", [])
            if "Familiar slots:" in str(line)
        ]
        # `ctl messages` returns chat newest first: the reply just sent is [0].
        return lines[0] if lines else None

    def slot_reply(previous: str | None = None, polls: int = 15) -> str:
        """Send /occultism slots and poll until a line differing from
        `previous` appears (or `polls` exhausted, returning what was last
        seen). A slow reply can never be read as the previous state."""
        run("chat", "/occultism slots")
        last = previous
        for _ in range(polls):
            wait(8)
            current = latest_slots_line()
            if current is None:
                continue
            last = current
            if previous is None or current != previous:
                return current
        if last is None:
            fail("no /occultism slots reply at all")
        return last

    # Start from a clean survival inventory with the ring in hotbar 0 and
    # cobblestone in hotbar 1, and open the survival inventory screen.
    raw("close")
    run("command", "gamemode survival @s")
    wait(8)
    run("command", "clear @s")
    wait(4)
    run("command", "item replace entity @s hotbar.0 with occultism:familiar_ring 1")
    run("command", "item replace entity @s hotbar.1 with minecraft:cobblestone 1")
    wait(8)
    got = counts()
    if got.get(RING, 0) != 1 or got.get(COBBLE, 0) != 1:
        fail(f"the ring/cobblestone were not given: counts={got}")
    run("open-inventory")
    wait(8)
    screen = run("screen")
    if screen.get("screen") != "inventory":
        fail(f"the inventory screen did not open: {screen.get('screen')!r}")
    listed = {int(slot["slot"]) for slot in screen.get("slots", [])}
    missing = [n for n in SLOTS if n not in listed]
    if missing:
        fail(
            "the five familiar slots are not registered in the inventory screen "
            f"(missing {missing}; slots {sorted(listed)})"
        )
    current = slot_reply()
    if current != EMPTY_LINE:
        fail(f"initial /occultism slots read {current!r}, expected {EMPTY_LINE!r}")
    print(f"  registered slots {SLOTS} are listed; readout: {current}")

    # Pick the ring up from hotbar 0 and click the hands slot (2001): the jar's
    # hands tag names only storage_remote and true_sight_staff, so the ring must
    # be refused and stay carried on the cursor.
    run("click-slot", "0")
    wait(10)
    if carried_item() != RING:
        fail(
            "clicking hotbar 0 did not put the ring on the cursor: "
            f"carried={carried_item()!r}"
        )
    run("click-slot", str(SLOTS[1]))
    wait(10)
    if carried_item() != RING:
        fail(
            "the hands slot (2001) accepted or dropped the ring: "
            f"carried={carried_item()!r}"
        )
    refused = slot_reply()
    if refused != EMPTY_LINE:
        fail(f"the hands slot accepted the familiar ring: {refused!r}")
    got = counts()
    if got.get(RING, 0) != 1:
        fail(
            "the ring left the player when the hands slot refused it: "
            f"counts={got}"
        )
    print(
        "  hands slot (2001) refused the ring; ring still carried, readout: "
        f"{refused}"
    )

    # With the ring still on the cursor, click the ring slot (2000): it equips.
    run("click-slot", str(SLOTS[0]))
    wait(12)
    equipped = slot_reply(previous=refused)
    present = "ring=occultism:familiar_ring x1" in equipped
    if selftest:
        if present:
            fail(
                "the ring slot read back the equipping click as "
                f"{equipped!r} (selftest: must fail)"
            )
        raw("close")
        wait(4)
        return 0
    if equipped != RING_LINE:
        fail(
            f"the ring slot read {equipped!r} after equipping, "
            f"expected {RING_LINE!r}"
        )
    got = counts()
    if got.get(RING, 0) != 0:
        fail(
            "the ring is still counted in the vanilla inventory after the "
            f"ring slot took it: counts={got}"
        )
    print(
        f"  ring equipped into slot 2000: readout {equipped}; "
        "vanilla ring count 1 -> 0"
    )

    # Cobblestone on the cursor must be refused by the occupied ring slot
    # (may_place: only the Curios ring tag is accepted there).
    run("click-slot", "1")
    wait(10)
    if carried_item() != COBBLE:
        fail(
            "clicking hotbar 1 did not put cobblestone on the cursor: "
            f"carried={carried_item()!r}"
        )
    run("click-slot", str(SLOTS[0]))
    wait(10)
    if carried_item() != COBBLE:
        fail(
            "the occupied ring slot took or dropped the cobblestone: "
            f"carried={carried_item()!r}"
        )
    after_cobble = slot_reply(previous=equipped, polls=4)
    if after_cobble != RING_LINE:
        fail(
            "cobblestone changed or displaced the equipped ring: "
            f"{after_cobble!r}"
        )
    got = counts()
    if got.get(COBBLE, 0) != 1:
        fail(
            "the ring slot swallowed or swapped the cobblestone: "
            f"counts={got}"
        )
    run("click-slot", "1")
    wait(10)
    if carried_item() is not None:
        fail(
            "putting the refused cobblestone back left it on the cursor: "
            f"carried={carried_item()!r}"
        )
    print(
        "  cobblestone refused by the occupied ring slot; ring readout "
        f"unchanged and cobblestone returned to hotbar 1"
    )

    # Take the ring back out: 2000 -> cursor -> hotbar 0.
    run("click-slot", str(SLOTS[0]))
    wait(12)
    if carried_item() != RING:
        fail(
            "clicking the ring slot did not put the ring on the cursor: "
            f"carried={carried_item()!r}"
        )
    out = slot_reply(previous=RING_LINE)
    if out != EMPTY_LINE:
        fail(f"taking the ring out left {out!r}, expected {EMPTY_LINE!r}")
    run("click-slot", "0")
    wait(12)
    if carried_item() is not None:
        fail(
            "hotbar 0 did not take the ring off the cursor: "
            f"carried={carried_item()!r}"
        )
    got = counts()
    if got.get(RING, 0) != 1:
        fail(
            "the ring did not return to the vanilla inventory after being "
            f"unequipped: counts={got}"
        )
    still_empty = slot_reply(previous=EMPTY_LINE, polls=4)
    if still_empty != EMPTY_LINE:
        fail(
            f"the slots read {still_empty!r} after the ring was taken back out"
        )
    print("  ring unequipped: readout empty again and vanilla ring count 0 -> 1")

    raw("close")
    wait(4)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
