# MSX and MSX2; includes free C-BIOS for cartridges.
LIBRETRO_BLUEMSX_VERSION = 75de53a3c851e1e951f09add6b59314cdf06b46b
LIBRETRO_BLUEMSX_SITE = $(call github,libretro,blueMSX-libretro,$(LIBRETRO_BLUEMSX_VERSION))
LIBRETRO_BLUEMSX_LICENSE = BSD-like, GPL-2.0+ (openMSX parts), BSD-2-Clause (C-BIOS)
LIBRETRO_BLUEMSX_LICENSE_FILES = license.txt

define LIBRETRO_BLUEMSX_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D) platform=unix \
		CC="$(TARGET_CC)" CXX="$(TARGET_CXX)" AR="$(TARGET_AR)" AS="$(TARGET_AS)"
endef

define LIBRETRO_BLUEMSX_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 $(@D)/bluemsx_libretro.so \
		$(TARGET_DIR)/usr/lib/libretro/bluemsx_libretro.so
	# The other upstream machine directories may carry proprietary BIOS ROMs.
	mkdir -p $(TARGET_DIR)/usr/share/libretro/bluemsx/Machines
	cp -r $(@D)/system/bluemsx/Databases $(TARGET_DIR)/usr/share/libretro/bluemsx/
	cd $(@D)/system/bluemsx/Machines && \
		cp -r 'MSX - C-BIOS' 'MSX2 - C-BIOS' 'MSX2+ - C-BIOS' \
			$(TARGET_DIR)/usr/share/libretro/bluemsx/Machines/
endef

$(eval $(generic-package))
