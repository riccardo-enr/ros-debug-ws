"""Render tmux ANSI captures (docs/img/raw/*.ans) into SVG terminal screenshots.

Capture: tmux capture-pane -e -p -t <pane> > docs/img/raw/<name>.ans
Run:     pixi run screens
"""

import os
from pathlib import Path

from rich.console import Console
from rich.text import Text

IMG = Path(__file__).resolve().parent.parent / "docs" / "img"
TITLES = {
    "01-breakpoint": "Conditional breakpoint on line 39 (count_ == 5)",
    "02-stopped": 'Stopped on tick 5: name = "imu", watch sensors_.size() = 2',
    "03-null": "After F10: s = 0x0, sensors_.size() = 3",
    "04-segfault": "After F10 again: SIGSEGV in Sensor::read (this=0x0)",
    "05-mppi-logpoint": "gdb log point in position_mppi_node: c ≈ 8.8 (hover g = 9.807), alt 2.28 m, wz ≈ 0",
}

with open(os.devnull, "w") as sink:
    for raw in sorted((IMG / "raw").glob("*.ans")):
        text = Text.from_ansi(raw.read_text())
        width = max(len(line) for line in text.plain.splitlines())
        console = Console(record=True, width=width, file=sink, color_system="truecolor")
        console.print(text, soft_wrap=True)
        out = IMG / f"{raw.stem}.svg"
        console.save_svg(str(out), title=TITLES.get(raw.stem, raw.stem))
        print(out)
