LIBRETRO_NP2KAI_VERSION = 5939e0c6d5985c4c08fc70f289a83290e5d3e6f7
LIBRETRO_NP2KAI_SITE = $(call github,AZO234,NP2kai,$(LIBRETRO_NP2KAI_VERSION))
LIBRETRO_NP2KAI_LICENSE = MIT, BSD-3-Clause, GPL-2.0+, bundled component notices
LIBRETRO_NP2KAI_LICENSE_FILES = LICENSE LICENSES/LICENSE.TXT LICENSES/dosbox-fpu/LICENSE-GPL.TXT LICENSES/mame/LICENSE-MAME-GPL.TXT

# Include the YMZ ADPCM implementation referenced by the libretro sound boards.
define LIBRETRO_NP2KAI_FIX_LINK
	sed -i '/^OBJECTS =/i SOURCES_C += $$(NP2_PATH)/sound/ymzadpcmg.c $$(NP2_PATH)/sound/ymzadpcmc.c' $(@D)/sdl/Makefile.libretro
endef
LIBRETRO_NP2KAI_POST_PATCH_HOOKS += LIBRETRO_NP2KAI_FIX_LINK

define LIBRETRO_NP2KAI_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D)/sdl -f Makefile.libretro platform=unix \
		NP2KAI_VERSION=rev.22+git NP2KAI_HASH=5939e0c \
		LDFLAGS="-Wl,--no-undefined" CC="$(TARGET_CC)" CXX="$(TARGET_CXX)" AR="$(TARGET_AR)"
endef

define LIBRETRO_NP2KAI_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 $(@D)/sdl/np2kai_libretro.so $(TARGET_DIR)/usr/lib/libretro/np2kai_libretro.so
	$(INSTALL) -D -m 0644 $(@D)/LICENSE $(TARGET_DIR)/usr/share/licenses/np2kai/LICENSE
	cp -r $(@D)/LICENSES $(TARGET_DIR)/usr/share/licenses/np2kai/
endef

$(eval $(generic-package))
