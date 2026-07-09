################################################################################
# mlx90640-driver
################################################################################

MLX90640_DRIVER_VERSION = 2.0.0
MLX90640_DRIVER_SITE = $(BR2_EXTERNAL_RAT_MONITOR_PATH)/../../kernel
MLX90640_DRIVER_SITE_METHOD = local
MLX90640_DRIVER_LICENSE = GPL-2.0

define MLX90640_DRIVER_COPY_UAPI
	mkdir -p $(@D)/include
	cp $(BR2_EXTERNAL_RAT_MONITOR_PATH)/../../../include/rat_monitor_ioctl.h \
		$(@D)/include/
endef
MLX90640_DRIVER_POST_RSYNC_HOOKS += MLX90640_DRIVER_COPY_UAPI

$(eval $(kernel-module))
$(eval $(generic-package))

