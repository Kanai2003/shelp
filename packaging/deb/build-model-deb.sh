#!/usr/bin/env bash
# Build a model .deb (Architecture: all).
#
#   packaging/deb/build-model-deb.sh --model g270-v4|g270|s135 --gguf <path> \
#       [--version <app/Cargo.toml version>] [--revision 1] [--out dist] [--compress xz|gzip|none]
#
# Output: <out>/shelp-model-<model>_all.deb  (stable release asset name)
# The gguf is installed as /usr/share/shelp/models/shelp-<model>.gguf.
# For g270 pass the release asset / shelp-g270-fixed.gguf, never the local
# shelp-g270.gguf (broken tokenizer). packaging/stage-models.sh does this for you.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
LICENSES="$REPO/packaging/licenses"

MODEL=""
GGUF=""
VERSION="$(sed -n 's/^version *= *"\(.*\)"/\1/p' "$REPO/app/Cargo.toml" | head -n1)"
REVISION="1"
OUT="$REPO/dist"
COMPRESS="xz"

die()  { echo "build-model-deb: error: $*" >&2; exit 1; }
usage() { sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --model)    MODEL="${2:?}"; shift 2 ;;
    --gguf)     GGUF="${2:?}"; shift 2 ;;
    --version)  VERSION="${2:?}"; shift 2 ;;
    --revision) REVISION="${2:?}"; shift 2 ;;
    --out)      OUT="${2:?}"; shift 2 ;;
    --compress) COMPRESS="${2:?}"; shift 2 ;;
    -h|--help)  usage 0 ;;
    *) echo "unknown argument: $1" >&2; usage 1 ;;
  esac
done

case "$MODEL" in g270-v4|g270-v2|g270|s135) ;; *) die "--model must be g270-v4, g270-v2, g270 or s135" ;; esac
[ -n "$GGUF" ] && [ -f "$GGUF" ] || die "--gguf file not found: ${GGUF:-<unset>}"
[ "$(head -c4 "$GGUF")" = "GGUF" ] || die "$GGUF is not a GGUF file"
case "$COMPRESS" in xz|gzip|none) ;; *) die "--compress must be xz, gzip or none" ;; esac
command -v dpkg-deb >/dev/null || die "dpkg-deb not found"

PKG="shelp-model-$MODEL"
DEBVER="$VERSION${REVISION:+-$REVISION}"
umask 022
WORK="$(mktemp -d "${TMPDIR:-/tmp}/shelp-model-deb.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
ROOT="$WORK/root"
DOC="$ROOT/usr/share/doc/$PKG"
MDIR="$ROOT/usr/share/shelp/models"
mkdir -p "$ROOT/DEBIAN" "$DOC" "$MDIR"

# Hard link into the staging tree when possible (files are 145-290 MB). A hard
# link shares the source's mode, so only link when it is already 0644; never
# chmod the caller's file.
if [ "$(stat -c %a "$GGUF")" = 644 ] && ln "$GGUF" "$MDIR/shelp-$MODEL.gguf" 2>/dev/null; then :; else
  rm -f "$MDIR/shelp-$MODEL.gguf"
  install -m 0644 "$GGUF" "$MDIR/shelp-$MODEL.gguf"
fi
SHA="$(sha256sum "$GGUF" | cut -d' ' -f1)"

indent() { sed -e 's/^[[:space:]]*$/./' -e 's/^/ /' "$1"; }

if [ "$MODEL" != s135 ]; then
  BASE="google/gemma-3-270m-it (Gemma 3, 270M parameters)"
  if [ "$MODEL" = g270-v4 ]; then
    SHORT="Gemma 3 270M fine-tune (v4), default model for shelp (preview)"
    MODNOTE="shelp-g270-v4 is a fine-tuned derivative of google/gemma-3-270m-it, modified by the shelp authors (full fine-tune on shelp-dataset-v2 and shelp-dataset-v3, converted to GGUF Q8_0)"
    LONG=" This package contains shelp-g270-v4, the default model used by shelp: a
 fine-tune of Google's gemma-3-270m-it for Debian, Arch, Fedora, openSUSE,
 Alpine and macOS, quantized to GGUF Q8_0. It is a preview (v4) model."
  elif [ "$MODEL" = g270-v2 ]; then
    SHORT="Gemma 3 270M LoRA fine-tune (v2), optional model for shelp (preview)"
    MODNOTE="shelp-g270-v2 is a fine-tuned derivative of google/gemma-3-270m-it, modified by the shelp authors (LoRA fine-tune on shelp-dataset-v2, merged into the weights, converted to GGUF Q8_0)"
    LONG=" This package contains shelp-g270-v2, the default model of shelp 0.2: a
 LoRA fine-tune of Google's gemma-3-270m-it, quantized to GGUF Q8_0.
 It is a preview (v2) model."
  else
    SHORT="Gemma 3 270M fine-tune (v1), optional model for shelp (preview)"
    MODNOTE="shelp-g270 is a fine-tuned derivative of google/gemma-3-270m-it, modified by the shelp authors (full fine-tune on the shelp shell-command dataset, converted to GGUF Q8_0)"
    LONG=" This package contains shelp-g270, the v1 Gemma model for shelp
 ('shelp --model g270'): a fine-tuned derivative of Google's gemma-3-270m-it,
 quantized to GGUF Q8_0. It is a preview (v1) model."
  fi
  LONG="$LONG
 .
 Gemma is provided under and subject to the Gemma Terms of Use found at
 ai.google.dev/gemma/terms. Use is subject to the Gemma Prohibited Use Policy;
 see /usr/share/doc/$PKG/copyright."
  # GEMMA_NOTICE.txt is written for shelp-g270-v4 (the default model); adapt the
  # model name and the modification note for other Gemma models.
  sed -e "s/shelp-g270-v4/shelp-$MODEL/g" \
      -e "s|^shelp-$MODEL is a fine-tuned derivative of .*|$MODNOTE|" \
      "$LICENSES/GEMMA_NOTICE.txt" > "$DOC/NOTICE"
  chmod 0644 "$DOC/NOTICE"
  {
  cat <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: shelp-$MODEL
Upstream-Contact: https://github.com/Kanai2003/shelp/issues
Source: https://huggingface.co/Kanai2003/shelp/tree/main/shelp-$MODEL
Disclaimer: $MODNOTE.
 .
 Gemma is provided under and subject to the Gemma Terms of Use found at
 ai.google.dev/gemma/terms
 .
 Use of this model is subject to the use restrictions in Section 3.2 of the
 Gemma Terms of Use, including the Gemma Prohibited Use Policy (reproduced
 below), which apply to every recipient and must be passed on to anyone this
 model is redistributed to. See also /usr/share/doc/$PKG/NOTICE.

Files: usr/share/shelp/models/shelp-$MODEL.gguf
Copyright: Google LLC (Gemma 3 base model weights)
           2026 The shelp authors (fine-tuning modifications)
License: Gemma-Terms-of-Use
Comment: Base model: https://huggingface.co/google/gemma-3-270m-it
 sha256 of the shipped file: $SHA

Files: usr/share/doc/shelp-model-$MODEL/*
Copyright: 2026 The shelp authors
License: MIT or Apache-2.0

License: Gemma-Terms-of-Use
EOF
  indent "$LICENSES/GEMMA_TERMS_OF_USE.txt"
  echo " ."
  echo " ========================================================================"
  echo " ."
  indent "$LICENSES/GEMMA_PROHIBITED_USE_POLICY.txt"
  echo
  echo "License: MIT"
  indent "$REPO/LICENSE-MIT" | sed '1,4d'
  echo
  cat <<'APACHE'
License: Apache-2.0
 Licensed under the Apache License, Version 2.0 (the "License");
 you may not use this file except in compliance with the License.
 You may obtain a copy of the License at
 .
     http://www.apache.org/licenses/LICENSE-2.0
 .
 Unless required by applicable law or agreed to in writing, software
 distributed under the License is distributed on an "AS IS" BASIS,
 WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 See the License for the specific language governing permissions and
 limitations under the License.
 .
 On Debian systems, the complete text of the Apache License, Version 2.0
 can be found in "/usr/share/common-licenses/Apache-2.0".
APACHE
  } > "$DOC/copyright"
else
  SHORT="SmolLM2 135M fine-tune, small model for shelp (preview)"
  BASE="HuggingFaceTB/SmolLM2-135M-Instruct (135M parameters)"
  MODNOTE="shelp-s135 is a fine-tuned derivative of HuggingFaceTB/SmolLM2-135M-Instruct, modified by the shelp authors (full fine-tune on the shelp shell-command dataset, converted to GGUF)"
  LONG=" This package contains shelp-s135, the smaller alternative model for
 shelp: a fine-tuned derivative of Hugging Face's SmolLM2-135M-Instruct
 (Apache-2.0). It is a preview (v1) model. Select it with
 'shelp --model s135' or SHELP_MODEL=s135."
  cat > "$DOC/NOTICE" <<EOF
NOTICE -- shelp-s135 model
==========================

$MODNOTE.

Base model: HuggingFaceTB/SmolLM2-135M-Instruct
  https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct
  Copyright Hugging Face, licensed under the Apache License, Version 2.0
  (/usr/share/common-licenses/Apache-2.0).

The file shelp-s135.gguf is a modified file: its weights differ from the
original SmolLM2-135M-Instruct weights.
EOF
  chmod 0644 "$DOC/NOTICE"
  cat > "$DOC/copyright" <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: shelp-s135
Upstream-Contact: https://github.com/Kanai2003/shelp/issues
Source: https://huggingface.co/Kanai2003/shelp/tree/main/shelp-$MODEL
Disclaimer: $MODNOTE.

Files: usr/share/shelp/models/shelp-s135.gguf
Copyright: Hugging Face (SmolLM2-135M-Instruct base model weights)
           2026 The shelp authors (fine-tuning modifications)
License: Apache-2.0
Comment: Base model: https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct
 sha256 of the shipped file: $SHA

Files: usr/share/doc/shelp-model-s135/*
Copyright: 2026 The shelp authors
License: MIT or Apache-2.0

License: Apache-2.0
 Licensed under the Apache License, Version 2.0 (the "License");
 you may not use this file except in compliance with the License.
 You may obtain a copy of the License at
 .
     http://www.apache.org/licenses/LICENSE-2.0
 .
 Unless required by applicable law or agreed to in writing, software
 distributed under the License is distributed on an "AS IS" BASIS,
 WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 See the License for the specific language governing permissions and
 limitations under the License.
 .
 On Debian systems, the complete text of the Apache License, Version 2.0
 can be found in "/usr/share/common-licenses/Apache-2.0".

License: MIT
EOF
  indent "$REPO/LICENSE-MIT" | sed '1,4d' >> "$DOC/copyright"
fi
chmod 0644 "$DOC/copyright"

cat > "$DOC/README" <<EOF
$PKG - model for shelp (preview)
$(printf '%*s' "$((${#PKG} + 26))" '' | tr ' ' '=')

Installs /usr/share/shelp/models/shelp-$MODEL.gguf, which the shelp CLI finds
automatically (run \`shelp models\` to check).

Base model: $BASE
$MODNOTE.

sha256: $SHA

License: see /usr/share/doc/$PKG/copyright and NOTICE.
Project: https://github.com/Kanai2003/shelp
EOF
chmod 0644 "$DOC/README"

# Lintian overrides: this package is distributed outside the Debian archive
# (GitHub releases / own apt repo), so there is no ITP bug to close.
mkdir -p "$ROOT/usr/share/lintian/overrides"
printf '%s: initial-upload-closes-no-bugs\n' "$PKG" > "$ROOT/usr/share/lintian/overrides/$PKG"
chmod 0644 "$ROOT/usr/share/lintian/overrides/$PKG"

DATE="$(date -R -u -d "@${SOURCE_DATE_EPOCH:-$(date +%s)}")"
cat > "$WORK/changelog" <<EOF
$PKG ($DEBVER) unstable; urgency=medium

  * Package shelp-$MODEL.gguf (preview).

 -- shelp maintainers <Kanai2003@users.noreply.github.com>  $DATE
EOF
gzip -9n -c "$WORK/changelog" > "$DOC/changelog.Debian.gz"
chmod 0644 "$DOC/changelog.Debian.gz"

SIZE="$(du -k -s --apparent-size "$ROOT" --exclude=DEBIAN | cut -f1)"
cat > "$ROOT/DEBIAN/control" <<EOF
Package: $PKG
Version: $DEBVER
Architecture: all
Maintainer: shelp maintainers <Kanai2003@users.noreply.github.com>
Installed-Size: $SIZE
Enhances: shelp
Section: utils
Priority: optional
Homepage: https://github.com/Kanai2003/shelp
Description: $SHORT
$LONG
EOF
(cd "$ROOT" && find usr -type f -print0 | sort -z | xargs -0 md5sum) > "$ROOT/DEBIAN/md5sums"
chmod 0644 "$ROOT/DEBIAN/control" "$ROOT/DEBIAN/md5sums"
find "$ROOT" -type d -exec chmod 0755 {} +

mkdir -p "$OUT"
DEB="$OUT/${PKG}_all.deb"
ZOPT=(-Z"$COMPRESS")
[ "$COMPRESS" = xz ] && ZOPT+=(-z6 --threads-max="$(nproc 2>/dev/null || echo 1)")
dpkg-deb --build --root-owner-group "${ZOPT[@]}" "$ROOT" "$DEB" >/dev/null 2>"$WORK/err" \
  || { [ "$COMPRESS" = xz ] && dpkg-deb --build --root-owner-group -Zxz "$ROOT" "$DEB" >/dev/null; } \
  || { cat "$WORK/err" >&2; die "dpkg-deb failed"; }
echo "build-model-deb: wrote $DEB ($(du -h "$DEB" | cut -f1)), Version $DEBVER, gguf sha256 $SHA"
