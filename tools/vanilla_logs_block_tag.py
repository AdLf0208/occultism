#!/usr/bin/env python3
"""Prove the two vanilla BLOCK log-tag cross-references with `execute if block`.

Called by `tools/e2e.sh` (phase AK) with the open game's control socket and one
probe position in the End arena.

The rule under test: the jar's `data/minecraft/tags/block/logs.json` and
`logs_that_burn.json` both reference `#occultism:otherworld_logs`, and a tag
reference inside a BLOCK tag resolves in the block registry - so the jar's
`data/occultism/tags/block/otherworld_logs.json` (the six otherwood
log-family block ids) must travel with them. The predicate under test is

    execute if block <pos> #minecraft:logs run say <marker>

which the server answers by running (or not running) the `say`: the marker
appears in the reply's chat only when the block at <pos> is a tag member.

What is proven, per probe block, for `#minecraft:logs`,
`#minecraft:logs_that_burn` and `#occultism:otherworld_logs`:

1. `occultism:otherworld_log`, `occultism:stripped_otherworld_log` and
   `occultism:otherworld_wood` are members of both vanilla tags and of the
   mod's own block tag - the six-member set the jar declares;
2. `minecraft:oak_log` is a member of both vanilla tags but NOT of the mod's
   tag - the vanilla differential, and the proof the mod tag names mod ids
   only (a tag that matched everything would pass 1 vacuously);
3. `minecraft:stone` and `occultism:otherstone` (a mod block that is not a
   log) are members of neither - the near misses that prove the predicate
   discriminates at all.

Every probe reads the placed block back first, so a refused `setblock` cannot
make a negative leg pass on air. `LOGS_BLOCK_NEGATIVE=1` inverts probe 1's
first expectation and the run must exit 1 (the counterfactual).

Exit 1 with the observed state on the first mismatch.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

# (block id, in minecraft:logs, in minecraft:logs_that_burn, in occultism:otherworld_logs)
PROBES = [
    ("occultism:otherworld_log", True, True, True),
    ("occultism:stripped_otherworld_log", True, True, True),
    ("occultism:otherworld_wood", True, True, True),
    ("minecraft:oak_log", True, True, False),
    ("minecraft:stone", False, False, False),
    ("occultism:otherstone", False, False, False),
]

TAGS = ["minecraft:logs", "minecraft:logs_that_burn", "occultism:otherworld_logs"]


def main() -> int:
    sock, ctl, x, y, z = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
    negative = os.environ.get("LOGS_BLOCK_NEGATIVE") == "1"

    def run(*args: str) -> dict:
        out = subprocess.run([ctl, "--socket", sock, *args], text=True, capture_output=True)
        try:
            return json.loads(out.stdout)
        except json.JSONDecodeError:
            raise SystemExit(f"LOGS BLOCK FAIL: ctl {' '.join(args)}: {out.stdout}{out.stderr}")

    def wait(ticks: int = 3) -> None:
        run("wait", str(ticks))

    def place(block: str) -> str:
        # Air first: a setblock of the same state would keep the old block.
        run("command", f"execute in minecraft:the_end run setblock {x} {y} {z} minecraft:air")
        wait(2)
        run("command", f"execute in minecraft:the_end run setblock {x} {y} {z} {block}")
        wait(3)
        got = run("block", x, y, z).get("block") or ""
        if got != block:
            raise SystemExit(f"LOGS BLOCK FAIL: setblock {block} read back '{got}' at {x} {y} {z}")
        return got

    def member(tag: str, marker: str) -> bool:
        reply = run(
            "command",
            f"execute if block {x} {y} {z} #{tag} run say {marker}",
        )
        return marker in json.dumps(reply)

    failures = 0
    for index, (block, in_logs, in_burn, in_mod) in enumerate(PROBES):
        place(block)
        for tag, want in zip(TAGS, (in_logs, in_burn, in_mod)):
            if negative and index == 0 and tag == TAGS[0]:
                want = not want  # the counterfactual: this leg must fail
            marker = f"LOGS_BLOCK_{index}_{tag.replace(':', '_').replace('/', '_')}"
            got = member(tag, marker)
            print(
                f"  {block} in #{tag}: {'matched' if got else 'not matched'}",
                flush=True,
            )
            if got != want:
                failures += 1
                raise SystemExit(
                    f"LOGS BLOCK FAIL: {block} in #{tag} "
                    f"{'matched' if got else 'did not match'}, expected "
                    f"{'a match' if want else 'no match'}"
                )
    if failures:
        return 1
    print(
        "  otherworld logs are in both vanilla block log tags and the mod block tag; "
        "oak is in the vanilla tags but not the mod tag; stone and otherstone in neither",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
