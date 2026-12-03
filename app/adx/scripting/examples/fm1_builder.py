"""Build a patch from scratch: a sine modulated by a saw, compiled to the FM-1 (device
mode, with its report) and played exactly as drawn on adX's fmx engine (free mode).
"""

from adx.scripting import api as adx

p = adx.project()
g = adx.fm1.build()
g.osc("A", "sine").osc("B", "saw", ratio=2).mod("B", "A", depth=40).out("A")

with p.undo_group("FM-1 builder"):
    result = g.play_device()
    free = g.play_free()

print(result.report())
assert result.score == 0
assert adx.fm1.voice.algorithm == result.algorithm
assert free.endswith("(free)")
