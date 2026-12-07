################################################################################
# Native ScummVM (i.e. not the libretro engine).
################################################################################
BANANA_SCUMMVM_VERSION = 2026.4.0
BANANA_SCUMMVM_SITE = https://downloads.scummvm.org/frs/scummvm/$(BANANA_SCUMMVM_VERSION)
BANANA_SCUMMVM_SOURCE = scummvm-$(BANANA_SCUMMVM_VERSION).tar.xz
BANANA_SCUMMVM_LICENSE = GPL-3.0+
BANANA_SCUMMVM_LICENSE_FILES = COPYING
BANANA_SCUMMVM_DEPENDENCIES = sdl2 zlib freetype libpng libvorbis jpeg libtheora host-pkgconf

# Use staged SDL flags, never the host desktop SDL or an upstream sdl-config.
define BANANA_SCUMMVM_CONFIGURE_CMDS
	printf '%s\n' '#!/bin/sh' \
		'case "$$1" in' \
		' --version) exec "$(PKG_CONFIG_HOST_BINARY)" --modversion sdl2 ;;' \
		' --cflags) exec "$(PKG_CONFIG_HOST_BINARY)" --cflags sdl2 ;;' \
		' --libs) exec "$(PKG_CONFIG_HOST_BINARY)" --libs sdl2 ;;' \
		' --prefix) echo "$(STAGING_DIR)/usr" ;;' \
		' *) exit 1 ;;' \
		'esac' > $(@D)/banana-sdl2-config
	chmod +x $(@D)/banana-sdl2-config
	cd $(@D) && $(TARGET_CONFIGURE_OPTS) $(TARGET_MAKE_ENV) \
		PKG_CONFIG_SYSROOT_DIR="$(STAGING_DIR)" \
		PKG_CONFIG_LIBDIR="$(STAGING_DIR)/usr/lib/pkgconfig:$(STAGING_DIR)/usr/share/pkgconfig" \
		SDL_CONFIG=banana-sdl2-config \
		./configure --host=$(GNU_TARGET_NAME) --backend=sdl --with-sdl-prefix=$(@D) \
			--prefix=/usr --disable-debug --disable-opengl-game --opengl-mode=none \
			--disable-detection-full --disable-sndio --disable-flac --disable-mad \
			--disable-updates --disable-cloud --disable-sdlnet --disable-fluidsynth --disable-imgui
endef

# ScummVM's configure accepts SDL_CONFIG basename and searches prefix/bin.
define BANANA_SCUMMVM_FIX_SDL_CONFIG_DIR
	mkdir -p $(@D)/bin
	ln -sf ../banana-sdl2-config $(@D)/bin/banana-sdl2-config
endef
BANANA_SCUMMVM_PRE_CONFIGURE_HOOKS += BANANA_SCUMMVM_FIX_SDL_CONFIG_DIR

define BANANA_SCUMMVM_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D)
endef

define BANANA_SCUMMVM_INSTALL_TARGET_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D) install DESTDIR="$(TARGET_DIR)"
endef

$(eval $(generic-package))
