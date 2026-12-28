"""Musical random style generator producing strict PSR-E 2-main SFF1 projects."""

from __future__ import annotations

from dataclasses import dataclass
import random

from .model import NoteEvent, StyleProject, VoiceSelection


@dataclass(frozen=True, slots=True)
class _GenreTemplate:
    label: str
    bpm_range: tuple[int, int]
    time_sig_num: int
    drum_kits: tuple[tuple[int, str], ...]
    bass_voices: tuple[tuple[int, str], ...]
    chord1_voices: tuple[tuple[int, str], ...]
    chord2_voices: tuple[tuple[int, str], ...]
    pad_voices: tuple[tuple[int, str], ...]
    phrase1_voices: tuple[tuple[int, str], ...]
    phrase2_voices: tuple[tuple[int, str], ...]
    kick_patterns_a: tuple[tuple[int, ...], ...]
    kick_patterns_b: tuple[tuple[int, ...], ...]
    snare_patterns: tuple[tuple[int, ...], ...]
    hat_mode: str  # "8th", "16th", "ride", "bossa", "waltz", "shuffle"
    use_perc: bool
    use_pad: bool
    use_phrase: bool


_GENRES: tuple[_GenreTemplate, ...] = (
    _GenreTemplate(
        label="Pop Rock",
        bpm_range=(108, 128),
        time_sig_num=4,
        drum_kits=((0, "Standard Kit 1"), (16, "Rock Kit"), (8, "Room Kit")),
        bass_voices=((33, "Electric Bass (finger)"), (34, "Electric Bass (pick)")),
        chord1_voices=((0, "Acoustic Grand Piano"), (1, "Bright Acoustic Piano"), (4, "Electric Piano 1")),
        chord2_voices=((27, "Electric Guitar (clean)"), (25, "Acoustic Guitar (steel)"), (29, "Overdriven Guitar")),
        pad_voices=((48, "String Ensemble 1"), (89, "Pad 2 (warm)")),
        phrase1_voices=((27, "Electric Guitar (clean)"), (26, "Electric Guitar (jazz)"), (65, "Alto Sax")),
        phrase2_voices=((61, "Brass Section"), (4, "Electric Piano 1")),
        kick_patterns_a=((0, 8), (0, 6, 8), (0, 8, 10)),
        kick_patterns_b=((0, 6, 8, 14), (0, 3, 8, 10), (0, 6, 8, 10)),
        snare_patterns=((4, 12),),
        hat_mode="8th",
        use_perc=True,
        use_pad=True,
        use_phrase=True,
    ),
    _GenreTemplate(
        label="8-Beat Ballad",
        bpm_range=(68, 84),
        time_sig_num=4,
        drum_kits=((0, "Standard Kit 1"), (40, "Brush Kit"), (8, "Room Kit")),
        bass_voices=((33, "Electric Bass (finger)"), (35, "Fretless Bass"), (32, "Acoustic Bass")),
        chord1_voices=((0, "Acoustic Grand Piano"), (4, "Electric Piano 1"), (5, "Electric Piano 2")),
        chord2_voices=((24, "Acoustic Guitar (nylon)"), (25, "Acoustic Guitar (steel)")),
        pad_voices=((48, "String Ensemble 1"), (49, "String Ensemble 2"), (89, "Pad 2 (warm)")),
        phrase1_voices=((73, "Flute"), (65, "Alto Sax"), (24, "Acoustic Guitar (nylon)")),
        phrase2_voices=((11, "Vibraphone"), (52, "Choir Aahs")),
        kick_patterns_a=((0, 8), (0, 10)),
        kick_patterns_b=((0, 6, 8), (0, 6, 10)),
        snare_patterns=((4, 12),),
        hat_mode="8th",
        use_perc=False,
        use_pad=True,
        use_phrase=True,
    ),
    _GenreTemplate(
        label="Funk Groove",
        bpm_range=(98, 116),
        time_sig_num=4,
        drum_kits=((0, "Standard Kit 1"), (8, "Room Kit"), (1, "Standard Kit 2")),
        bass_voices=((36, "Slap Bass 1"), (33, "Electric Bass (finger)"), (37, "Slap Bass 2")),
        chord1_voices=((7, "Clavi"), (4, "Electric Piano 1"), (16, "Drawbar Organ")),
        chord2_voices=((28, "Electric Guitar (muted)"), (27, "Electric Guitar (clean)")),
        pad_voices=((62, "Synth Brass 1"), (89, "Pad 2 (warm)")),
        phrase1_voices=((61, "Brass Section"), (66, "Tenor Sax"), (56, "Trumpet")),
        phrase2_voices=((28, "Electric Guitar (muted)"), (59, "Muted Trumpet")),
        kick_patterns_a=((0, 3, 10), (0, 6, 10)),
        kick_patterns_b=((0, 3, 7, 10, 14), (0, 3, 6, 10)),
        snare_patterns=((4, 12), (4, 12, 15)),
        hat_mode="16th",
        use_perc=True,
        use_pad=False,
        use_phrase=True,
    ),
    _GenreTemplate(
        label="Synth Pop",
        bpm_range=(118, 132),
        time_sig_num=4,
        drum_kits=((24, "Electronic Kit"), (25, "Analog Kit")),
        bass_voices=((38, "Synth Bass 1"), (39, "Synth Bass 2")),
        chord1_voices=((90, "Pad 3 (polysynth)"), (5, "Electric Piano 2"), (81, "Lead 2 (sawtooth)")),
        chord2_voices=((27, "Electric Guitar (clean)"), (90, "Pad 3 (polysynth)")),
        pad_voices=((89, "Pad 2 (warm)"), (50, "Synth Strings 1"), (94, "Pad 7 (halo)")),
        phrase1_voices=((80, "Lead 1 (square)"), (81, "Lead 2 (sawtooth)"), (88, "Pad 1 (new age)")),
        phrase2_voices=((10, "Music Box"), (99, "FX 4 (atmosphere)")),
        kick_patterns_a=((0, 4, 8, 12),),
        kick_patterns_b=((0, 4, 8, 12), (0, 4, 8, 12, 14)),
        snare_patterns=((4, 12),),
        hat_mode="16th",
        use_perc=True,
        use_pad=True,
        use_phrase=True,
    ),
    _GenreTemplate(
        label="Bossa Latin",
        bpm_range=(114, 136),
        time_sig_num=4,
        drum_kits=((32, "Jazz Kit"), (40, "Brush Kit"), (0, "Standard Kit 1")),
        bass_voices=((32, "Acoustic Bass"), (35, "Fretless Bass")),
        chord1_voices=((24, "Acoustic Guitar (nylon)"), (4, "Electric Piano 1")),
        chord2_voices=((0, "Acoustic Grand Piano"), (11, "Vibraphone")),
        pad_voices=((48, "String Ensemble 1"), (89, "Pad 2 (warm)")),
        phrase1_voices=((73, "Flute"), (65, "Alto Sax"), (59, "Muted Trumpet")),
        phrase2_voices=((11, "Vibraphone"), (24, "Acoustic Guitar (nylon)")),
        kick_patterns_a=((0, 6, 8, 14), (0, 3, 8, 11)),
        kick_patterns_b=((0, 3, 6, 8, 11, 14),),
        snare_patterns=((0, 3, 6, 10, 12),),  # cross-stick feel
        hat_mode="bossa",
        use_perc=True,
        use_pad=True,
        use_phrase=True,
    ),
    _GenreTemplate(
        label="Classic Waltz",
        bpm_range=(96, 132),
        time_sig_num=3,
        drum_kits=((0, "Standard Kit 1"), (40, "Brush Kit"), (32, "Jazz Kit")),
        bass_voices=((32, "Acoustic Bass"), (33, "Electric Bass (finger)")),
        chord1_voices=((0, "Acoustic Grand Piano"), (21, "Accordion"), (24, "Acoustic Guitar (nylon)")),
        chord2_voices=((24, "Acoustic Guitar (nylon)"), (48, "String Ensemble 1")),
        pad_voices=((48, "String Ensemble 1"), (49, "String Ensemble 2")),
        phrase1_voices=((40, "Violin"), (73, "Flute"), (21, "Accordion")),
        phrase2_voices=((71, "Clarinet"), (11, "Vibraphone")),
        kick_patterns_a=((0,),),
        kick_patterns_b=((0,), (0, 8)),
        snare_patterns=((4, 8),),
        hat_mode="waltz",
        use_perc=False,
        use_pad=True,
        use_phrase=True,
    ),
    _GenreTemplate(
        label="Country Beat",
        bpm_range=(112, 134),
        time_sig_num=4,
        drum_kits=((8, "Room Kit"), (0, "Standard Kit 1")),
        bass_voices=((34, "Electric Bass (pick)"), (32, "Acoustic Bass")),
        chord1_voices=((25, "Acoustic Guitar (steel)"), (3, "Honky-tonk Piano")),
        chord2_voices=((0, "Acoustic Grand Piano"), (27, "Electric Guitar (clean)")),
        pad_voices=((48, "String Ensemble 1"), (89, "Pad 2 (warm)")),
        phrase1_voices=((105, "Banjo"), (110, "Fiddle"), (27, "Electric Guitar (clean)")),
        phrase2_voices=((22, "Harmonica"), (25, "Acoustic Guitar (steel)")),
        kick_patterns_a=((0, 8),),
        kick_patterns_b=((0, 8), (0, 6, 8)),
        snare_patterns=((4, 12),),
        hat_mode="8th",
        use_perc=True,
        use_pad=False,
        use_phrase=True,
    ),
    _GenreTemplate(
        label="Swing Blues",
        bpm_range=(92, 118),
        time_sig_num=4,
        drum_kits=((32, "Jazz Kit"), (40, "Brush Kit"), (0, "Standard Kit 1")),
        bass_voices=((32, "Acoustic Bass"), (33, "Electric Bass (finger)")),
        chord1_voices=((16, "Drawbar Organ"), (0, "Acoustic Grand Piano"), (26, "Electric Guitar (jazz)")),
        chord2_voices=((26, "Electric Guitar (jazz)"), (4, "Electric Piano 1")),
        pad_voices=((18, "Rock Organ"), (89, "Pad 2 (warm)")),
        phrase1_voices=((22, "Harmonica"), (66, "Tenor Sax"), (29, "Overdriven Guitar")),
        phrase2_voices=((56, "Trumpet"), (16, "Drawbar Organ")),
        kick_patterns_a=((0, 8), (0, 6, 12)),
        kick_patterns_b=((0, 4, 8, 12), (0, 6, 8, 14)),
        snare_patterns=((4, 12),),
        hat_mode="ride",
        use_perc=False,
        use_pad=True,
        use_phrase=True,
    ),
)

_VOICINGS_CM7: tuple[tuple[int, ...], ...] = (
    (48, 55, 59, 64),  # C3 G3 B3 E4
    (52, 55, 59, 60),  # E3 G3 B3 C4
    (48, 52, 55, 59),  # C3 E3 G3 B3
    (55, 59, 60, 64),  # G3 B3 C4 E4
)

_STYLE_ADJECTIVES: tuple[str, ...] = (
    "Sunny",
    "Midnight",
    "Golden",
    "Electric",
    "Smooth",
    "Retro",
    "Velvet",
    "Coastal",
    "Urban",
    "Bright",
    "Classic",
    "Warm",
)


def generate_random_style(
    *,
    seed: int | None = None,
    division: int = 480,
) -> tuple[StyleProject, str]:
    """Generate a cohesive, musical, strictly valid PSR-E 2-main ``StyleProject``.

    Returns:
        A tuple ``(project, summary)`` describing the chosen genre, tempo, and time signature.
    """
    rng = random.Random(seed)
    genre = rng.choice(_GENRES)
    bpm = float(rng.randint(genre.bpm_range[0], genre.bpm_range[1]))
    ts_num = genre.time_sig_num
    name = f"{rng.choice(_STYLE_ADJECTIVES)} {genre.label}"

    proj = StyleProject.create_default(name=name, tempo_bpm=bpm, division=division)
    proj.time_sig_num = ts_num
    proj.time_sig_denom_pow = 2

    # Musical bar counts per section
    main_bars = rng.choice((2, 4)) if ts_num == 4 else rng.choice((2, 4))
    proj.get_section("Intro A").bars = rng.choice((2, 4)) if ts_num == 4 else 2
    proj.get_section("Main A").bars = main_bars
    proj.get_section("Fill In AA").bars = 1
    proj.get_section("Main B").bars = main_bars
    proj.get_section("Fill In BB").bars = 1
    proj.get_section("Ending A").bars = 2

    # Voice selections & balanced mix
    drum_prog, drum_name = rng.choice(genre.drum_kits)
    bass_prog, bass_name = rng.choice(genre.bass_voices)
    ch1_prog, ch1_name = rng.choice(genre.chord1_voices)
    ch2_prog, ch2_name = rng.choice(genre.chord2_voices)
    pad_prog, pad_name = rng.choice(genre.pad_voices)
    ph1_prog, ph1_name = rng.choice(genre.phrase1_voices)
    ph2_prog, ph2_name = rng.choice(genre.phrase2_voices)

    proj.channels[8].voice = VoiceSelection(127, 0, drum_prog, drum_name)
    proj.channels[9].voice = VoiceSelection(127, 0, drum_prog, drum_name)
    proj.channels[10].voice = VoiceSelection(0, 0, bass_prog, bass_name)
    proj.channels[11].voice = VoiceSelection(0, 0, ch1_prog, ch1_name)
    proj.channels[12].voice = VoiceSelection(0, 0, ch2_prog, ch2_name)
    proj.channels[13].voice = VoiceSelection(0, 0, pad_prog, pad_name)
    proj.channels[14].voice = VoiceSelection(0, 0, ph1_prog, ph1_name)
    proj.channels[15].voice = VoiceSelection(0, 0, ph2_prog, ph2_name)

    # Balanced mixer defaults with slight randomness
    proj.channels[8].mixer.volume = rng.randint(58, 76)
    proj.channels[8].mixer.pan = rng.choice((48, 56, 72, 80))
    proj.channels[9].mixer.volume = rng.randint(102, 116)
    proj.channels[9].mixer.reverb = rng.randint(24, 42)
    proj.channels[10].mixer.volume = rng.randint(96, 110)
    proj.channels[10].mixer.pan = 64
    proj.channels[10].mixer.reverb = rng.randint(8, 22)
    proj.channels[11].mixer.volume = rng.randint(76, 92)
    proj.channels[11].mixer.pan = rng.randint(42, 56)
    proj.channels[11].mixer.reverb = rng.randint(32, 50)
    proj.channels[12].mixer.volume = rng.randint(68, 86)
    proj.channels[12].mixer.pan = rng.randint(72, 88)
    proj.channels[12].mixer.reverb = rng.randint(32, 50)
    proj.channels[13].mixer.volume = rng.randint(60, 78)
    proj.channels[13].mixer.pan = 64
    proj.channels[13].mixer.reverb = rng.randint(48, 68)
    proj.channels[13].mixer.chorus = rng.randint(12, 32)
    proj.channels[14].mixer.volume = rng.randint(72, 88)
    proj.channels[14].mixer.pan = rng.randint(36, 52)
    proj.channels[14].mixer.reverb = rng.randint(36, 56)
    proj.channels[15].mixer.volume = rng.randint(64, 80)
    proj.channels[15].mixer.pan = rng.randint(76, 94)
    proj.channels[15].mixer.reverb = rng.randint(38, 58)

    # Pick consistent rhythmic motifs for the whole style
    steps_per_bar = ts_num * 4
    step = max(1, division // 4)
    beat = division
    kick_a = rng.choice(genre.kick_patterns_a)
    kick_b = rng.choice(genre.kick_patterns_b)
    snare_pat = rng.choice(genre.snare_patterns)
    voicing = rng.choice(_VOICINGS_CM7)
    voicing_b = tuple(min(76, n + 12) for n in voicing[:3]) if rng.random() < 0.35 else voicing
    perc_note = rng.choice((54, 56, 39))  # Tambourine, Cowbell, or Hand Clap
    enable_perc = genre.use_perc and rng.random() < 0.75
    enable_ch2_in_a = rng.random() < 0.55
    enable_pad = genre.use_pad and rng.random() < 0.85
    enable_phrase = genre.use_phrase and rng.random() < 0.8

    # Construct repeatable melodic motif in C Maj7
    motif_pool = (60, 64, 67, 71, 72, 74, 76)
    motif_steps = (0, 2, 4, 6, 8, 10, 12, 14) if ts_num == 4 else (0, 4, 8, 10)
    chosen_steps = sorted(rng.sample(motif_steps, k=min(len(motif_steps), rng.randint(3, 5))))
    motif = [(s, rng.choice(motif_pool), rng.randint(1, 2) * step) for s in chosen_steps]

    def add_drums(sec_name: str, *, variant: str) -> None:
        sec = proj.get_section(sec_name)
        drum = sec.tracks[9].notes
        perc = sec.tracks[8].notes
        kick_pat = kick_b if variant in ("main_b", "fill_b") else kick_a
        use_ride = variant == "main_b" or (genre.hat_mode == "ride" and variant != "intro")
        snare_note = 37 if genre.hat_mode == "bossa" else 38

        for bar in range(sec.bars):
            base = bar * steps_per_bar * step
            if variant in ("fill_a", "fill_b"):
                # Musical pickup fill
                drum.append(NoteEvent(base + 0, step, 36, 110))
                drum.append(NoteEvent(base + 0, step, snare_note, 92))
                tom_seq = (47, 45, 43, 38) if variant == "fill_b" else (47, 43, 38)
                fill_start = max(1, steps_per_bar - len(tom_seq) * 2)
                for i, tom in enumerate(tom_seq):
                    st = fill_start + i * 2
                    if st < steps_per_bar:
                        drum.append(NoteEvent(base + st * step, step, tom, 96 + i * 6))
                if variant == "fill_b" and steps_per_bar >= 12:
                    drum.append(NoteEvent(base + (steps_per_bar - 1) * step, step, 49, 112))
                continue

            if bar == 0 and variant in ("main_b", "ending"):
                drum.append(NoteEvent(base, beat // 2, 49, 112))

            for st in kick_pat:
                if st < steps_per_bar:
                    drum.append(NoteEvent(base + st * step, step, 36, 110 if st == 0 else rng.randint(96, 108)))

            if variant != "intro" or bar == sec.bars - 1:
                for st in snare_pat:
                    if st < steps_per_bar:
                        drum.append(NoteEvent(base + st * step, step, snare_note, rng.randint(94, 108)))

            # Hats / Ride
            hat_note = 51 if use_ride else 42
            if genre.hat_mode == "waltz":
                for b in range(ts_num):
                    drum.append(NoteEvent(base + b * beat, step, hat_note, 86 if b == 0 else 72))
            elif genre.hat_mode == "16th":
                for st in range(steps_per_bar):
                    vel = 88 if st % 4 == 0 else (72 if st % 2 == 0 else 58)
                    note = 46 if (variant == "main_b" and st == steps_per_bar - 2) else hat_note
                    drum.append(NoteEvent(base + st * step, max(30, step - 20), note, vel))
            elif genre.hat_mode == "bossa":
                for st in range(0, steps_per_bar, 2):
                    drum.append(NoteEvent(base + st * step, step, hat_note, 82 if st % 4 == 0 else 66))
            else:
                for st in range(0, steps_per_bar, 2):
                    vel = 86 if st % 4 == 0 else 68
                    drum.append(NoteEvent(base + st * step, step, hat_note, vel))

            # Optional Ch 9 Sub-Rhythm percussion
            if enable_perc and variant in ("main_a", "main_b"):
                for b in range(ts_num):
                    if b % 2 == 1 or variant == "main_b":
                        perc.append(NoteEvent(base + b * beat, step, perc_note, 72 if b % 2 == 1 else 58))

    def add_bass(sec_name: str, *, busy: bool) -> None:
        sec = proj.get_section(sec_name)
        bass = sec.tracks[10].notes
        for bar in range(sec.bars):
            base = bar * steps_per_bar * step
            if ts_num == 3:
                bass.append(NoteEvent(base, beat * 2 - 40, 36, 104))
                bass.append(NoteEvent(base + 2 * beat, beat - 40, 43, 94))
            elif not busy:
                bass.append(NoteEvent(base, beat * 2 - 40, 36, 104))
                bass.append(NoteEvent(base + 2 * beat, beat - 40, 36, 98))
                bass.append(NoteEvent(base + 3 * beat, beat - 40, 43, 94))
            else:
                for eighth in range(8):
                    note = 43 if eighth in (3, 7) else (40 if eighth == 5 else 36)
                    vel = 106 if eighth % 2 == 0 else 90
                    bass.append(NoteEvent(base + eighth * 2 * step, 2 * step - 30, note, vel))

    def add_chords(sec_name: str, *, dense: bool, include_ch2: bool) -> None:
        sec = proj.get_section(sec_name)
        ch1 = sec.tracks[11].notes
        ch2 = sec.tracks[12].notes
        for bar in range(sec.bars):
            base = bar * steps_per_bar * step
            if ts_num == 3:
                for b in (1, 2):
                    for n in voicing:
                        ch1.append(NoteEvent(base + b * beat, beat - 50, n, 80))
                if include_ch2:
                    for n in voicing_b:
                        ch2.append(NoteEvent(base, 3 * beat - 60, n, 72))
            elif not dense:
                for b in (0, 2):
                    for n in voicing:
                        ch1.append(NoteEvent(base + b * beat, 2 * beat - 80, n, 82))
                if include_ch2:
                    for b in (1, 3):
                        for n in voicing_b:
                            ch2.append(NoteEvent(base + b * beat, beat - 60, n, 72))
            else:
                for b in range(ts_num):
                    for n in voicing:
                        ch1.append(NoteEvent(base + b * beat, beat - 60, n, 86 if b % 2 == 0 else 78))
                if include_ch2:
                    for st in (2, 6, 10, 14):
                        for n in voicing_b:
                            ch2.append(NoteEvent(base + st * step, step * 2 - 40, n, 74))

    def add_pad(sec_name: str) -> None:
        if not enable_pad:
            return
        sec = proj.get_section(sec_name)
        pad = sec.tracks[13].notes
        bar_ticks = steps_per_bar * step
        for bar in range(sec.bars):
            base = bar * bar_ticks
            for n in (48, 55, 59):
                pad.append(NoteEvent(base, bar_ticks - 40, n, 68))

    def add_phrases(sec_name: str, *, include_counter: bool) -> None:
        if not enable_phrase:
            return
        sec = proj.get_section(sec_name)
        ph1 = sec.tracks[14].notes
        ph2 = sec.tracks[15].notes
        for bar in range(sec.bars):
            base = bar * steps_per_bar * step
            for st, note, length in motif:
                if st < steps_per_bar:
                    ph1.append(NoteEvent(base + st * step, length, note, 84))
            if include_counter and bar % 2 == 1:
                ph2.append(NoteEvent(base + 0, beat, 64, 72))
                ph2.append(NoteEvent(base + beat, beat, 67, 76))

    # Populate all 6 default 2-main sections
    add_drums("Intro A", variant="intro")
    add_bass("Intro A", busy=False)
    add_chords("Intro A", dense=False, include_ch2=False)
    add_pad("Intro A")

    add_drums("Main A", variant="main_a")
    add_bass("Main A", busy=False)
    add_chords("Main A", dense=False, include_ch2=enable_ch2_in_a)
    if enable_pad and rng.random() < 0.5:
        add_pad("Main A")

    add_drums("Fill In AA", variant="fill_a")
    add_bass("Fill In AA", busy=False)

    add_drums("Main B", variant="main_b")
    add_bass("Main B", busy=True)
    add_chords("Main B", dense=True, include_ch2=True)
    add_pad("Main B")
    add_phrases("Main B", include_counter=True)

    add_drums("Fill In BB", variant="fill_b")
    add_bass("Fill In BB", busy=True)

    # Ending A cadence
    end_sec = proj.get_section("Ending A")
    bar_ticks = steps_per_bar * step
    end_sec.tracks[9].notes.extend(
        [
            NoteEvent(0, beat // 2, 49, 114),
            NoteEvent(0, beat // 2, 36, 112),
            NoteEvent(bar_ticks, beat, 49, 118),
            NoteEvent(bar_ticks, beat, 36, 116),
        ]
    )
    end_sec.tracks[10].notes.extend(
        [
            NoteEvent(0, bar_ticks - 40, 36, 106),
            NoteEvent(bar_ticks, max(beat, bar_ticks - beat), 36, 110),
        ]
    )
    for n in voicing:
        end_sec.tracks[11].notes.append(NoteEvent(0, bar_ticks - 40, n, 84))
        end_sec.tracks[11].notes.append(NoteEvent(bar_ticks, max(beat, bar_ticks - beat), n, 88))
    if enable_pad:
        for n in (48, 55, 59):
            end_sec.tracks[13].notes.append(NoteEvent(bar_ticks, max(beat, bar_ticks - beat), n, 72))

    summary = f"{genre.label} · {ts_num}/4 · {int(bpm)} BPM · {drum_name} + {ch1_name}"
    return proj, summary
