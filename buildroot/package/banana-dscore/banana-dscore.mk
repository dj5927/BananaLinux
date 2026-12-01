################################################################################
#
# Nintendo DS: DSCore / DSperate (experimental)
#
################################################################################
BANANA_DSCORE_VERSION = a9691b9e4408518594adfe07211cd716f000f9b6
BANANA_DSCORE_SITE = https://github.com/kleinrein/rgds-core.git
BANANA_DSCORE_SITE_METHOD = git
BANANA_DSCORE_SUBDIR = dscore
BANANA_DSCORE_LICENSE = GPL-3.0+
BANANA_DSCORE_LICENSE_FILES = dscore/LICENSE
BANANA_DSCORE_DEPENDENCIES = sdl2 sdl2_ttf host-pkgconf
BANANA_DSCORE_SUPPORTS_IN_SOURCE_BUILD = NO
BANANA_DSCORE_CONF_OPTS = -DDSPERATE_TUNE=-mtune=cortex-a55 -DDSPERATE_VERSION=0.9.2-BananaOS \
	-DDSPERATE_TESTS=OFF -DDSPERATE_HEADLESS=OFF -DDSPERATE_WAYLAND=OFF \
	-DDSPERATE_CHEEVOS=OFF -DDSPERATE_NET=OFF -DDSPERATE_HARDEN=ON \
	-DDSPERATE_VULKAN=OFF
BANANA_DSCORE_MAKE_OPTS = dsperate

define BANANA_DSCORE_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(BANANA_DSCORE_BUILDDIR)/src/frontend/sdl/dsperate $(TARGET_DIR)/usr/bin/banana-dscore
endef

$(eval $(cmake-package))
