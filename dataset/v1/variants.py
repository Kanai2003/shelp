"""The trained shelp models, and the one place their names are defined.

Every artifact for a model uses the same name, so nothing has to be renamed
by hand:

    name       shelp:s135                      what the model calls itself,
                                               and its Ollama tag
    slug       shelp-s135                      the same name for file systems
                                               (":" is not allowed in Windows
                                               paths and confuses some tools)
    data       dataset/v1/data/variants/shelp-s135/   per-model training data
    model dir  models/shelp-s135/                  Modelfiles + model card (repo root)
    GGUF       models/shelp-s135/shelp-s135.gguf   also the release asset name

Add a model by adding a Variant here and, if it needs one, a chat format in
make_variants.py.
"""

from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent   # dataset/v1/
ROOT = HERE.parent.parent                 # repository root


@dataclass(frozen=True)
class Variant:
    key: str          # short id used on the command line: s135, g270
    base_model: str   # Hugging Face model to fine-tune
    chat_format: str  # "chatml" or "gemma"; see make_variants.py

    @property
    def name(self):
        return f"shelp:{self.key}"

    @property
    def ollama_tag(self):
        return self.name

    @property
    def slug(self):
        return self.name.replace(":", "-")

    @property
    def data_dir(self):
        return HERE / "data" / "variants" / self.slug

    @property
    def model_dir(self):
        return ROOT / "models" / self.slug

    @property
    def gguf(self):
        return self.model_dir / f"{self.slug}.gguf"


VARIANTS = {
    "s135": Variant("s135", "HuggingFaceTB/SmolLM2-135M-Instruct", "chatml"),
    "g270": Variant("g270", "google/gemma-3-270m-it", "gemma"),
}

# Longest name, used by validate.py to check answer length after filling.
LONGEST_NAME = max((v.name for v in VARIANTS.values()), key=len)
