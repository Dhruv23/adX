"""Edit the FM-1 track's voice from a script: a two-operator bass.

``adx.fm1`` works on the dx7 channel named "FM-1" (made on first use) whether or not the
device is connected; with it connected and live, every line below plays on it.
"""

from adx.scripting import api as adx

p = adx.project()
fm1 = adx.fm1

with p.undo_group("FM-1 script bass"):
    fm1.voice.algorithm = 5
    fm1.voice.feedback = 3
    fm1.voice.op[1].level = 99
    fm1.voice.op[1].ratio = 1.0
    fm1.voice.op[2].level = 78
    fm1.voice.op[2].ratio = 2.0
    fm1.voice.op[2].env.rate = [99, 55, 30, 60]
    fm1.voice.op[2].env.level = [99, 70, 40, 0]
    fm1.voice.name = "SCRIPT BAS"
    fm1.mono = True

assert fm1.voice.algorithm == 5
assert list(fm1.voice.op[2].env.level) == [99, 70, 40, 0]
assert fm1.voice.name == "SCRIPT BAS"
