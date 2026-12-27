# bbgen

A small Python tool that generates binaural / isochronic / monaural beat tracks, and can also turn your own music into **8D** or **16D** audio. Built and tested on a Steam Deck (Desktop Mode, KDE), but it should run on any Linux box with Python 3.

All sounds are synthesized from scratch. No audio is bundled, and the presets are original designs *inspired by* publicly described entrainment techniques. This project is not affiliated with any commercial product.

## Features

- **Beat layers** (all phase-locked to one beat clock): binaural pairs, harmonic layers, isochronic pulses, monaural beats, a pink-noise bed, a drone, and optional 40 Hz gamma bursts.
- **Presets** with beat ramps and descents (alpha, theta, delta, Schumann, and more). Run `--list` to see them.
- **Your own presets** via a JSON file (see `examples/my_preset.json`).
- **Mix under your own music** (files or whole album folders), gapless, with adjustable beat level.
- **8D**: the music circles around your head (default one turn every 12 s).
- **16D**: two sources circle in opposite directions and drift near/far.
- `--no-beats` for pure 8D/16D conversion with no beat layer.
- `--vary N` shifts the carrier and event timing so repeated tracks stay fresh.
- FLAC (16/24-bit) or WAV output.

## Install

```bash
git clone https://github.com/bulletblizzard-ai/bbgen.git ~/bbgen
python3 -m venv ~/bbgen-env
~/bbgen-env/bin/pip install -r ~/bbgen/requirements.txt
```

## Usage

### Menu launcher (KDE / Steam Deck)

```bash
~/bbgen/bbgen-menu.sh
```

Pick tones only, mix under your own albums, or 8D/16D music only. It uses KDE dialogs when `kdialog` is available and plain text prompts otherwise. The menu expects the repo at `~/bbgen` and the venv at `~/bbgen-env`, and writes to `~/Music/Binaural`.

### Command line

```bash
cd ~/bbgen
~/bbgen-env/bin/python bbgen.py --list
~/bbgen-env/bin/python bbgen.py --preset alpha-calm
~/bbgen-env/bin/python bbgen.py --preset deep-meditation --vary 7 --minutes 30
~/bbgen-env/bin/python bbgen.py --config examples/my_preset.json

# 8D / 16D on your own music, no beats
~/bbgen-env/bin/python bbgen.py --music ~/Music/"Some Album" --no-beats --8d
~/bbgen-env/bin/python bbgen.py --music ~/Music/"Some Album" --no-beats --16d 20

# beats mixed under music, joined into one long file
~/bbgen-env/bin/python bbgen.py --preset theta-joy --music ~/Music/"Some Album" --layer-db -14 --join "my session"
```

Useful options: `--minutes`, `--vary`, `--peak-db`, `--sr`, `--format {flac,wav}`, `--bits {16,24}`, `--layer-db` (-20 subtle … -8 clear), `--keep-noise`, `--outdir`. Run `bbgen.py --help` for all of them.

## Tips

- Binaural beats need **headphones**. Turn crossfeed off (e.g. in EasyEffects) and keep the volume low.
- Isochronic and monaural layers also work on speakers.

## Disclaimer

This is a hobby audio tool, **not a medical device**, and it makes no health claims. Don't use it while driving or operating machinery. Avoid it if you have epilepsy or a seizure disorder, or are unsure it's safe for you. The gamma preset is for short sessions only. Keep volumes low.

Only process music you have the right to use, and respect the copyright of any audio you convert.

## License

[MIT](LICENSE)
