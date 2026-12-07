"""Command-line entry point."""

import argparse
import json
import sys
import webbrowser
from pathlib import Path
from dataclasses import asdict
from . import __version__
from .codec import PROFILES, encode, decode, inspect, verify
from .player_export import player_index, export_player

EXT = ".wdε"


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="wde", description="wdε — a playful reverse-fidelity transform codec"
    )
    p.add_argument("--version", action="version", version=__version__)
    s = p.add_subparsers(dest="cmd", required=True)
    e = s.add_parser("encode", help="encode PCM WAV as .wdε")
    e.add_argument("input", type=Path)
    e.add_argument("output", type=Path)
    e.add_argument("--profile", type=int, choices=PROFILES, default=2)
    e.add_argument("--force", action="store_true")
    d = s.add_parser("decode", help="decode .wdε to a conservative-volume WAV preview")
    d.add_argument("input", type=Path)
    d.add_argument("output", type=Path)
    d.add_argument("--art", action="store_true")
    d.add_argument("--force", action="store_true")
    for name in ("inspect", "verify"):
        q = s.add_parser(name)
        q.add_argument("input", type=Path)
    player = s.add_parser("player", help="open or export the browser encoder/decoder workbench")
    modes = player.add_mutually_exclusive_group()
    modes.add_argument("--url", action="store_true", help="print the local file URL without opening")
    modes.add_argument("--export", type=Path, metavar="HTML", help="save a standalone offline HTML")
    player.add_argument("--force", action="store_true", help="replace an existing export")
    a = p.parse_args(argv)
    try:
        if a.cmd == "player":
            if a.export is not None:
                print(export_player(a.export, overwrite=a.force))
                return 0
            if a.force:
                raise ValueError("--force applies only with --export")
            path = player_index()
            print(path.as_uri())
            if a.url:
                return 0
            if not webbrowser.open(path.as_uri()):
                raise ValueError(
                    "browser could not be opened; open the printed file URL manually"
                )
            return 0
        if a.cmd in ("encode", "decode"):
            if a.cmd == "encode" and a.output.suffix.lower() != EXT:
                raise ValueError("output extension must be .wdε (Greek epsilon U+03B5)")
            if a.cmd == "decode" and a.output.suffix.lower() != ".wav":
                raise ValueError("decoded output must have .wav extension")
            if a.output.exists() and not a.force:
                raise ValueError("output exists; use --force to replace it")
            if a.cmd == "encode":
                encode(a.input, a.output, a.profile, overwrite=a.force)
            else:
                decode(a.input, a.output, a.art, overwrite=a.force)
            print(a.output)
            return 0
        info = inspect(a.input) if a.cmd == "inspect" else verify(a.input)
        print(
            json.dumps(
                {
                    **asdict(info),
                    "duration_seconds": info.duration,
                    "actual_kbps": info.bitrate_kbps,
                    "verified": a.cmd == "verify",
                },
                indent=2,
            )
        )
        return 0
    except (OSError, ValueError, TypeError) as exc:
        print(f"wde: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
