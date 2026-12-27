#!/usr/bin/env python3
"""bbgen menu - cross-platform launcher (Windows / Linux / macOS). Mirrors bbgen-menu.sh."""
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.expanduser("~"), "Music", "Binaural")

PRESETS = [
    ("alpha-calm", "Alpha Calm - 9 Hz relaxed focus (20 min)"),
    ("schumann", "Schumann - 7.83 Hz, rain (30 min)"),
    ("theta-joy", "Theta Joy - 5 Hz meditation (30 min)"),
    ("ocean-theta", "Ocean Theta - theta under ocean surf (40 min)"),
    ("deep-meditation", "Deep Meditation - stepped descent (45 min)"),
    ("deep-delta", "Deep Delta - 4 / 2 Hz (30 min)"),
    ("epsilon-descent", "Epsilon Descent - down to 0.2 Hz (40 min)"),
    ("sleep-descent", "Sleep - 10 to 2 Hz, fades out (40 min)"),
    ("focus-gamma", "Focus - beta + 40 Hz bursts (20 min, max 1x/day)"),
]
LENGTHS = [("std", "Standard length"), ("20", "20 minutes"), ("30", "30 minutes"),
           ("45", "45 minutes"), ("60", "60 minutes"), ("90", "90 minutes")]
MOVES = [("none", "No - normal stereo"),
         ("8d", "8D - circles around you (one turn every 12 s)"),
         ("16d", "16D - two layers circle opposite ways, near and far")]


def pick(title, options):
    print("\n" + title)
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}) {label}")
    while True:
        n = input("Number (empty = cancel): ").strip()
        if not n:
            return None
        if n.isdigit() and 1 <= int(n) <= len(options):
            return options[int(n) - 1][0]
        print("  Not a valid number.")


def yesno(question):
    return input(f"{question} [y/n] ").strip().lower().startswith("y")


def pick_folder():
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        d = filedialog.askdirectory(title="Pick an album folder",
                                    initialdir=os.path.join(os.path.expanduser("~"), "Music"))
        root.destroy()
        return d or None
    except Exception:
        d = input("Album folder path (drag the folder into this window): ").strip().strip('"')
        return d or None


def run(args):
    cmd = [sys.executable, os.path.join(HERE, "bbgen.py")] + args + ["--outdir", OUT]
    print("\n" + " ".join(f'"{c}"' if " " in c else c for c in cmd) + "\n")
    subprocess.run(cmd, check=False)


def main():
    print("=== bbgen ===")
    mode = pick("Tones only, or under your own music?", [
        ("tones", "Tones only (with soft noise bed)"),
        ("music", "Mix under my own album(s)"),
        ("spaceonly", "8D / 16D music only - no beats")])
    if not mode:
        return
    preset = "alpha-calm"
    if mode != "spaceonly":
        preset = pick("Which session?", PRESETS)
        if not preset:
            return
    vary = str(random.randint(1, 900))

    if mode == "tones":
        mv = pick("Should the background move around your head? (the beats always stay still)", MOVES)
        space = [f"--{mv}"] if mv and mv != "none" else []
        ln = pick("How long?", LENGTHS)
        length = ["--minutes", ln] if ln and ln != "std" else []
        print(f"\nMaking {preset} (variation {vary})...")
        run(["--preset", preset, "--vary", vary] + space + length)
    else:
        folders = []
        while True:
            f = pick_folder()
            if f:
                folders.append(f)
                print("  +", f)
            if not yesno("Add another album folder to the same mix?"):
                break
        if not folders:
            print("No folder chosen.")
            return
        mv = pick("Should the music move around your head?", MOVES)
        if mode == "spaceonly" and mv in (None, "none"):
            mv = "8d"
        space = [f"--{mv}"] if mv and mv != "none" else []
        nobeats = []
        level = "-14"
        if mode == "spaceonly":
            nobeats = ["--no-beats"]
        else:
            lv = pick("How loud should the beats be under the music?", [
                ("normal", "Normal (recommended)"),
                ("subtle", "Barely audible"),
                ("clear", "Clearly audible (strongest effect)")])
            level = {"subtle": "-20", "clear": "-9"}.get(lv, "-14")
        ln = pick("How long should the session be?", [("std", "As long as the music")] + LENGTHS[1:])
        length = ["--minutes", ln] if ln and ln != "std" else []
        join = []
        if not length and yesno("Join everything into ONE long file? (No = one file per track)"):
            join = ["--join", f"{mv if mode == 'spaceonly' else preset} mix {vary}"]
        run(["--preset", preset, "--vary", vary, "--music"] + folders
            + [f"--layer-db={level}"] + space + nobeats + length + join)

    print(f"\nFinished. Your files are in: {OUT}")
    print("Remember: crossfeed OFF, low volume.")
    if sys.platform.startswith("win"):
        os.startfile(OUT) if os.path.isdir(OUT) else None


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
