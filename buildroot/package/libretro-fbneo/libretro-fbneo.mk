################################################################################
# FBNeo: aleksei74/FBNeo low-spec, pinned for reproducibility.
################################################################################

LIBRETRO_FBNEO_VERSION = 156ce7fea73a10b0baa808007e221856c7d36fc5
LIBRETRO_FBNEO_SITE = $(call github,aleksei74,FBNeo,$(LIBRETRO_FBNEO_VERSION))
LIBRETRO_FBNEO_LICENSE = LicenseRef-FBNeo-NonCommercial, BSD-3-Clause
LIBRETRO_FBNEO_LICENSE_FILES = src/license.txt LICENSE.md src/burn/snd/ymfm_LICENSE.txt
LIBRETRO_FBNEO_DEPENDENCIES = zlib libegl libgles

define LIBRETRO_FBNEO_BUILD_CMDS
	# Match the ROCKNIXK package's dynamic C++ runtime change.
	sed -i 's/LDFLAGS += -static-libgcc -static-libstdc++/LDFLAGS += -static-libgcc/' $(@D)/src/burner/libretro/Makefile
	# AArch64 has Advanced SIMD; HAVE_NEON=1 adds an ARM32-only GCC flag.
	$(TARGET_MAKE_ENV) CFLAGS="$(TARGET_CFLAGS)" CXXFLAGS="$(TARGET_CXXFLAGS)" \
		$(MAKE) -C $(@D)/src/burner/libretro platform=unix CC="$(TARGET_CC)" CXX="$(TARGET_CXX)" \
		AR="$(TARGET_AR)" USE_CYCLONE=0 HAVE_NEON=0 profile=performance GIT_VERSION=$(shell printf "%.9s" "$(LIBRETRO_FBNEO_VERSION)")
endef

define LIBRETRO_FBNEO_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 $(@D)/src/burner/libretro/fbneo_libretro.so $(TARGET_DIR)/usr/lib/libretro/fbneo_libretro.so
	$(INSTALL) -D -m 0644 $(@D)/src/license.txt $(TARGET_DIR)/usr/share/licenses/fbneo/license.txt
	$(INSTALL) -D -m 0644 $(@D)/LICENSE.md $(TARGET_DIR)/usr/share/licenses/fbneo/LICENSE.md
	$(INSTALL) -D -m 0644 $(@D)/src/burn/snd/ymfm_LICENSE.txt $(TARGET_DIR)/usr/share/licenses/fbneo/ymfm_LICENSE.txt
	$(INSTALL) -D -m 0644 $(@D)/metadata/hiscore.dat $(TARGET_DIR)/usr/share/banana/fbneo/hiscore.dat
endef

$(eval $(generic-package))
