################################################################################
# Kairo98 v1.6.3, native BananaFront adapter.
# The corresponding source archive contains the 21/W snapshot, ymfm and native
# host/CHD inputs plus our changes. Android app code and artwork are not built.
################################################################################
LIBRETRO_KAIRO98_VERSION = 1.6.3-1
LIBRETRO_KAIRO98_SOURCE = kairo98-banana-native-$(LIBRETRO_KAIRO98_VERSION).tar.gz
LIBRETRO_KAIRO98_SITE = $(BR2_EXTERNAL_BANANA_PATH)/../system/kairo98
LIBRETRO_KAIRO98_SITE_METHOD = file
LIBRETRO_KAIRO98_LICENSE = GPL-2.0-or-later, BSD-2-Clause, BSD-3-Clause, MIT, public domain
LIBRETRO_KAIRO98_LICENSE_FILES = COPYING LICENSE.md third_party/np21w/LICENSES/LICENSE.TXT third_party/ymfm/LICENSE third_party/spleen/LICENSE third_party/shinonome/LICENSE
LIBRETRO_KAIRO98_SUBDIR = kairo98/src/main/cpp
LIBRETRO_KAIRO98_CONF_OPTS = -DKAIRO_BANANA_LIBRETRO=ON -DCMAKE_POLICY_VERSION_MINIMUM=3.10
define LIBRETRO_KAIRO98_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(HOST_DIR)/bin/cmake --build $(LIBRETRO_KAIRO98_BUILDDIR) --target kairo98_libretro -j$(PARALLEL_JOBS)
endef

define LIBRETRO_KAIRO98_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(LIBRETRO_KAIRO98_BUILDDIR)/kairo98_libretro.so $(TARGET_DIR)/usr/lib/libretro/kairo98_libretro.so
	$(INSTALL) -D -m 0644 $(@D)/kairo98/src/main/assets/font/kairo98-font.bmp $(TARGET_DIR)/usr/share/banana/kairo98/FONT.BMP
	$(INSTALL) -D -m 0644 $(@D)/COPYING $(TARGET_DIR)/usr/share/licenses/kairo98/COPYING
	$(INSTALL) -D -m 0644 $(@D)/docs/licensing.md $(TARGET_DIR)/usr/share/licenses/kairo98/upstream-notices.md
endef
$(eval $(cmake-package))
