################################################################################
# SwanStation: official libretro engine, ARM64 Makefile build.
################################################################################
LIBRETRO_SWANSTATION_VERSION = b3ba8349cb284da25ee05404818bfc533711fa47
LIBRETRO_SWANSTATION_SITE = $(call github,libretro,swanstation,$(LIBRETRO_SWANSTATION_VERSION))
LIBRETRO_SWANSTATION_LICENSE = GPL-3.0
LIBRETRO_SWANSTATION_LICENSE_FILES = LICENSE

define LIBRETRO_SWANSTATION_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D) -f Makefile.libretro platform=unix CPU_ARCH=aarch64 CC="$(TARGET_CC)" CXX="$(TARGET_CXX)" GIT_VERSION=b3ba834 GIT_HASH=b3ba834
endef

define LIBRETRO_SWANSTATION_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 $(@D)/swanstation_libretro.so $(TARGET_DIR)/usr/lib/libretro/swanstation_libretro.so
	$(INSTALL) -D -m 0644 $(@D)/LICENSE $(TARGET_DIR)/usr/share/licenses/swanstation/LICENSE
endef

$(eval $(generic-package))
