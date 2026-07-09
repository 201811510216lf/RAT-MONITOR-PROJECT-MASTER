MELEXIS_DIR ?= ../../vendor/melexis-mlx90640
BUILD_DIR ?= build
CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra

API_C := $(MELEXIS_DIR)/functions/MLX90640_API.c
API_HEADERS := $(MELEXIS_DIR)/headers
OUTPUT := $(BUILD_DIR)/libmlx90640_calibration.so

.PHONY: all clean check-vendor

all: $(OUTPUT)

check-vendor:
	@test -f "$(API_C)" || { \
		echo "Missing Melexis API. Run scripts/fetch_melexis_library.sh"; \
		exit 1; \
	}

$(OUTPUT): check-vendor mlx90640_calibration_bridge.c mlx90640_calibration_bridge.h
	@mkdir -p "$(BUILD_DIR)"
	$(CC) $(CFLAGS) -fPIC -shared \
		-I"$(API_HEADERS)" \
		mlx90640_calibration_bridge.c "$(API_C)" \
		-lm -o "$@"

clean:
	rm -rf "$(BUILD_DIR)"
