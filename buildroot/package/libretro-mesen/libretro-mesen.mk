# mesen: native Linux AArch64 libretro core.
LIBRETRO_MESEN_VERSION = db07fcfce64cb09e95b4c61bff39d94c457eeddb
LIBRETRO_MESEN_SITE = $(call github,libretro,Mesen,$(LIBRETRO_MESEN_VERSION))
LIBRETRO_MESEN_LICENSE = GPL-3.0+
LIBRETRO_MESEN_LICENSE_FILES = LICENSE

define LIBRETRO_MESEN_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D)/Libretro platform=unix \
		CC="$(TARGET_CC) -mcpu=cortex-a55" CXX="$(TARGET_CXX) -mcpu=cortex-a55" \
		AR="$(TARGET_AR)" AS="$(TARGET_AS)" GIT_VERSION='"db07fcfc"'
endef

define LIBRETRO_MESEN_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 $(@D)/Libretro/mesen_libretro.so \
		$(TARGET_DIR)/usr/lib/libretro/mesen_libretro.so
endef

$(eval $(generic-package))
