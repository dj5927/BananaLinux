################################################################################
#
# pokedaisy-sdl2
#
################################################################################

# PokeDaisy needs the official 0.8.0 touch-to-mouse fix on its lower panel.
# Keep this SDL build private so existing emulators retain their SDL behavior.
POKEDAISY_SDL2_VERSION = 2.32.10
POKEDAISY_SDL2_SOURCE = SDL2-$(POKEDAISY_SDL2_VERSION).tar.gz
POKEDAISY_SDL2_SITE = https://www.libsdl.org/release
POKEDAISY_SDL2_LICENSE = Zlib
POKEDAISY_SDL2_LICENSE_FILES = LICENSE.txt
POKEDAISY_SDL2_DEPENDENCIES = sdl2
POKEDAISY_SDL2_CONF_ENV = $(SDL2_CONF_ENV)
POKEDAISY_SDL2_CONF_OPTS = $(SDL2_CONF_OPTS)

define POKEDAISY_SDL2_APPLY_PATCHES
	$(APPLY_PATCHES) $(@D) $(BR2_EXTERNAL_BANANA_PATH)/patches/sdl2 '000[12]-*.patch'
	$(APPLY_PATCHES) $(@D) $(POKEDAISY_SDL2_PKGDIR) '000[34]-*.patch.diff'
endef
POKEDAISY_SDL2_POST_PATCH_HOOKS += POKEDAISY_SDL2_APPLY_PATCHES

define POKEDAISY_SDL2_INSTALL_TARGET_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D) DESTDIR=$(@D)/private-target install
	$(INSTALL) -d $(TARGET_DIR)/usr/lib/pokedaisy/lib
	cp -a $(@D)/private-target/usr/lib/libSDL2-2.0.so.0* $(TARGET_DIR)/usr/lib/pokedaisy/lib/
	$(INSTALL) -D -m 0644 $(@D)/LICENSE.txt $(TARGET_DIR)/usr/lib/pokedaisy/licenses/SDL2-Zlib.txt
endef

$(eval $(autotools-package))
