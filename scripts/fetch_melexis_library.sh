#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
DEST="$ROOT/vendor/melexis-mlx90640"
REPO="https://github.com/melexis/mlx90640-library.git"

if [ -f "$DEST/functions/MLX90640_API.c" ] && \
   [ -f "$DEST/headers/MLX90640_API.h" ]; then
    echo "Melexis library already present: $DEST"
    exit 0
fi

mkdir -p "$ROOT/vendor"
git clone --depth 1 "$REPO" "$DEST"

test -f "$DEST/LICENSE"
test -f "$DEST/functions/MLX90640_API.c"
test -f "$DEST/headers/MLX90640_API.h"
test -f "$DEST/headers/MLX90640_I2C_Driver.h"

echo "Fetched official Melexis MLX90640 library into $DEST"

