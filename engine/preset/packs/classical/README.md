# classical

The Phase 16 pack (plans/phase_16.md): every instrument of the symphony orchestra, the
concert and marching band and the rock/jazz band. Each instrument uses the most
realistic source available - VSCO 2 CE and VCSL (CC0), Salamander Grand V3 (CC BY 3.0,
credit Alexander Holm) - and every one has a synthesized `(Synth)` fallback, so it never
plays silence. Instruments no CC0 library records (English horn, contrabassoon, bari
sax, cornet, euphonium, mellophone, celesta, ...) are synthesized and tagged
"known weak".

Multi-articulation presets share one keyswitch map from C0 (key 12): Sustain 12,
Staccato 13, Pizzicato 14, Tremolo 15, Mute 16, Non-Vibrato 17, Spiccato 18, Vibrato 19,
Harmon Mute 20, Straight Mute 21, Expressive 22, Roll 23. Each articulation also ships
as its own preset. Sustains crossfade on `dynamics` (CC1); shorts follow velocity.

Built by `tools/packs/build_classical.py`; the files here are its output.
