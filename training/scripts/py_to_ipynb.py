#!/usr/bin/env python3
"""Turn a percent-format notebook script (# %% / # %% [markdown]) into a .ipynb for Kaggle or Colab.

    python3 training/scripts/py_to_ipynb.py training/notebooks/v2/shelp_g270_lora_v2.py

Writes the .ipynb next to the .py (same name). The .py is the source of truth: edit it, then rerun this.
"""
import json
import pathlib
import sys


def convert(py: pathlib.Path) -> pathlib.Path:
    cells, kind, buf = [], None, []

    def flush():
        lines = buf[:]
        while lines and not lines[-1].strip():
            lines.pop()
        while lines and not lines[0].strip():
            lines.pop(0)
        if kind is None or not lines:
            return
        if kind == "markdown":
            lines = [l[2:] if l.startswith("# ") else l.lstrip("#") for l in lines]
            cells.append({"cell_type": "markdown", "metadata": {}, "source": _src(lines)})
        else:
            cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": _src(lines)})

    for line in py.read_text().splitlines():
        if line.startswith("# %%"):
            flush()
            kind, buf = ("markdown" if "[markdown]" in line else "code"), []
        else:
            buf.append(line)
    flush()
    nb = {"nbformat": 4, "nbformat_minor": 5, "cells": cells,
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}, "accelerator": "GPU",
                       "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True, "isGpuEnabled": True}}}
    for i, c in enumerate(nb["cells"]):
        c["id"] = f"cell-{i:02d}"
    out = py.with_suffix(".ipynb")
    out.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n")
    return out


def _src(lines):
    return [l + "\n" for l in lines[:-1]] + [lines[-1]]


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print("wrote", convert(pathlib.Path(arg)))
