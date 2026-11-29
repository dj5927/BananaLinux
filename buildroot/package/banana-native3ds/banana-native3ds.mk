# Pinned target runtime; full corresponding source and build recipe: system/native3ds.
BANANA_NATIVE3DS_VERSION = 0.5.3.6.53
BANANA_NATIVE3DS_SITE = https://github.com/dj5927/BananaLinux/releases/download/v$(BANANA_NATIVE3DS_VERSION)
BANANA_NATIVE3DS_SOURCE = banana-native3ds-runtime-$(BANANA_NATIVE3DS_VERSION).tar.gz
BANANA_NATIVE3DS_LICENSE = MIT, OFL-1.1, MPL-2.0, Apache-2.0
BANANA_NATIVE3DS_LICENSE_FILES = usr/lib/banana/3ds-native/LICENSE usr/lib/banana/3ds-native/THIRD_PARTY_LICENSES.txt usr/lib/banana/3ds-native/NotoSansKR-OFL.txt
BANANA_NATIVE3DS_DEPENDENCIES = python3
define BANANA_NATIVE3DS_INSTALL_TARGET_CMDS
	cp -a $(@D)/usr/. $(TARGET_DIR)/usr/
endef
$(eval $(generic-package))
