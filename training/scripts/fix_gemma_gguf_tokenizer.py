#!/usr/bin/env python3
"""Repair the tokenizer table of a shelp:g270 GGUF made by the v1 notebook.

Why: the v1 notebook re-saved Gemma's tokenizer with transformers 5, which drops
added_tokens.json. llama.cpp's Gemma converter needs that file to mark special
tokens such as <start_of_turn> / <end_of_turn> as *control* tokens. Without it
they are stored as plain text, Ollama spells them out letter by letter in the
prompt, and the model answers a garbled prompt (missing "command:" lines,
"You are shelp…"). The trained weights are fine.

What this does: copies every tensor of the input GGUF byte for byte, and
replaces only tokenizer.ggml.{tokens,scores,token_type} with the ones llama.cpp
writes from Gemma's original, unmodified tokenizer files (--vocab-only). The
vocabulary itself is identical; fine-tuning never changes it.

    training/.cache/venv/bin/python training/scripts/fix_gemma_gguf_tokenizer.py \
        ~/Downloads/shelp-g270.gguf models/shelp-g270/shelp-g270.gguf

Write the repaired file under the release name models/shelp-g270/shelp-g270.gguf:
that is the name the committed Modelfile and models/download.sh use. (On the
maintainer's laptop the v1 files are kept as shelp-g270-asdownloaded.gguf,
the broken original, and shelp-g270-fixed.gguf, a hard link to shelp-g270.gguf.)

Needs training/.cache/ from convert_to_gguf.sh (llama.cpp + venv). The input
file is never modified.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CACHE = Path(__file__).resolve().parents[1] / ".cache"
sys.path.insert(0, str(CACHE / "llama.cpp" / "gguf-py"))
import gguf  # noqa: E402
from gguf.scripts.gguf_new_metadata import MetadataDetails, copy_with_new_metadata  # noqa: E402

BASE = "google/gemma-3-270m-it"        # tokenizer source; falls back to an ungated mirror
MIRROR = "unsloth/gemma-3-270m-it"
KEYS = ("tokenizer.ggml.tokens", "tokenizer.ggml.scores", "tokenizer.ggml.token_type")


def reference_vocab(workdir):
    from huggingface_hub import snapshot_download
    patterns = ["*.json", "tokenizer.model"]
    try:
        snap = snapshot_download(BASE, allow_patterns=patterns)
    except Exception:
        snap = snapshot_download(MIRROR, allow_patterns=patterns)
    src = Path(workdir) / "orig"
    shutil.copytree(snap, src)
    out = Path(workdir) / "vocab.gguf"
    subprocess.run([sys.executable, str(CACHE / "llama.cpp" / "convert_hf_to_gguf.py"), str(src),
                    "--vocab-only", "--outfile", str(out)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return gguf.GGUFReader(out)


def control_count(reader):
    return sum(t == gguf.TokenType.CONTROL for t in reader.fields["tokenizer.ggml.token_type"].contents())


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    if src.resolve() == dst.resolve():
        sys.exit("write to a new file; the input is kept unchanged")
    reader = gguf.GGUFReader(src)
    arch = reader.fields["general.architecture"].contents()
    if arch != "gemma3":
        sys.exit(f"{src} is {arch}, not gemma3: nothing to fix")
    with tempfile.TemporaryDirectory() as tmp:
        ref = reference_vocab(tmp)
        if ref.fields["tokenizer.ggml.tokens"].contents() and \
                len(ref.fields["tokenizer.ggml.tokens"].contents()) != len(reader.fields["tokenizer.ggml.tokens"].contents()):
            sys.exit("vocabulary sizes differ: not the same tokenizer")
        new = {}
        for key in KEYS:
            f = ref.fields[key]
            new[key] = MetadataDetails(f.types[0], f.contents(), sub_type=f.types[-1])
        print(f"control tokens: input {control_count(reader)}, reference {control_count(ref)}")
        writer = gguf.GGUFWriter(dst, arch=arch, endianess=reader.endianess)
        copy_with_new_metadata(reader, writer, new, remove_metadata=[])
    fixed = gguf.GGUFReader(dst)
    assert control_count(fixed) == control_count(ref)
    assert len(fixed.tensors) == len(reader.tensors)
    print(f"wrote {dst} ({dst.stat().st_size / 1e6:.0f} MB, {len(fixed.tensors)} tensors copied unchanged, "
          f"{control_count(fixed)} control tokens)")


if __name__ == "__main__":
    main()
