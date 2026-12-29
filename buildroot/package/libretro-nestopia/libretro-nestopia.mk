# nestopia: native Linux AArch64 libretro core.
LIBRETRO_NESTOPIA_VERSION = f7f5868259ded630f4d6a6cb5837d11425b37864
LIBRETRO_NESTOPIA_SITE = $(call github,libretro,nestopia,$(LIBRETRO_NESTOPIA_VERSION))
LIBRETRO_NESTOPIA_LICENSE = GPL-2.0+
LIBRETRO_NESTOPIA_LICENSE_FILES = COPYING

define LIBRETRO_NESTOPIA_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D)/libretro platform=unix \
		CC="$(TARGET_CC) -mcpu=cortex-a55" CXX="$(TARGET_CXX) -mcpu=cortex-a55" \
		AR="$(TARGET_AR)" AS="$(TARGET_AS)" GIT_VERSION='"f7f58682"'
endef

define LIBRETRO_NESTOPIA_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 $(@D)/libretro/nestopia_libretro.so \
		$(TARGET_DIR)/usr/lib/libretro/nestopia_libretro.so
endef

$(eval $(generic-package))
