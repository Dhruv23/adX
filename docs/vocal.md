# Singing with the Voice instrument

The `vocal` pack (plans/phase_19.md) gives the Voice instrument presets, stacks and chains
like any synth. What it doesn't give you is a voice: adX never ships a voicebank, because
most UTAU banks' licences forbid redistributing them. You bring your own.

## 1. Choose and install a bank

Any UTAU voicebank works: a folder holding `oto.ini` (or sub-folders that do, as Kasane
Teto's VCV, CV and power banks are laid out). Unzip it somewhere permanent. Banks with
Japanese file names are fine; `oto.ini` and `character.txt` are read as Shift-JIS or
UTF-8, whichever they are.

Then point adX at it once: **Preferences > Paths > Default voicebank**. From then on, a
Voice preset dropped on a channel plays that bank, set in the same undo step as the
preset. A channel can still have its own bank (`VOICEBANK=` in the channel's text).

Without a default, a Voice preset shows "needs a voicebank" in the browser, and applying
it leaves the channel silent with one warning (`ADX3008`). Nothing breaks.

## 2. The presets

Every preset was tuned against Kasane Teto and says so. On another bank, start from
`Natural` and move gender and breathiness first.

| Preset | What it changes from Natural |
|---|---|
| Natural | gender 0, breathiness 50, peak compression 86 %, vibrato 25 cents at 5.5 Hz after 0.3 s |
| Bright Pop | gender -15 (brighter), breathiness 35, compression 90 %, vibrato 15 cents |
| Soft Whisper | breathiness 90, compression 70 %, consonant velocity 0.4 |
| Deep | gender +35 |
| Child-like | gender -45, tuned 5 cents sharp |
| Robotic | no vibrato, compression 100 %, breathiness 20 - pair it with `Hyperpop Hard Tune` |
| Belt | gender -5, breathiness 25, consonant velocity 0.8, vibrato 40 cents arriving at 0.4 s |
| Ballad | breathiness 60, vibrato 30 cents at 5 Hz arriving at 0.5 s |

**Stacks** layer the Voice: `Double Track` (two takes, +-6 cents, 12 ms apart, panned),
`Choir of One` (four layers of different gender and timing into an ensemble and a hall),
`Octave Stack`, `Harmony Third` (a major third up; for your scale's own third, use the
piano roll's scale-degree transpose). A stack is at most four layers: each layer is a
render-cache entry.

**Chains** work on Voice or on recorded vocals: `Hyperpop Hard Tune`, `Vocaloid Duet`,
`Nightcore`, `Phonk Vocal`, `Radio`, `Airy Pop`, `Distorted Scream`, `Telephone`.

## 3. How the flags map

UTAU resamplers read flags; the Voice instrument has parameters. They mean roughly the
same thing, but flag behaviour depends on the resampler, so treat this as a starting point.

| Parameter | Range | UTAU flag |
|---|---|---|
| `gender` | -100..100 | `g` (negative is brighter, smaller; positive darker, bigger) |
| `breathiness` | 0..100 | `B` |
| `peakCompression` | 0..100 % | `P` |
| `tuning` | +-100 cents | none (a fine-tune) |
| `velocity` | 0..1 | consonant velocity |
| `vibrato.depth`, `.rate`, `.delay` | cents, Hz, seconds | the note's vibrato |
