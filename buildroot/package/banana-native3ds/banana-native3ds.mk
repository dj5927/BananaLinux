# Pinned target runtime; full corresponding source and build recipe: system/native3ds.
BANANA_NATIVE3DS_VERSION = 0.5.3.6.56
BANANA_NATIVE3DS_SITE = https://github.com/dj5927/BananaLinux/releases/download/v$(BANANA_NATIVE3DS_VERSION)
BANANA_NATIVE3DS_SOURCE = banana-native3ds-runtime-$(BANANA_NATIVE3DS_VERSION).tar.gz
BANANA_NATIVE3DS_LICENSE = MIT, OFL-1.1, MPL-2.0, Apache-2.0
BANANA_NATIVE3DS_LICENSE_FILES = usr/lib/banana/3ds-native/LICENSE usr/lib/banana/3ds-native/THIRD_PARTY_LICENSES.txt usr/lib/banana/3ds-native/NotoSansKR-OFL.txt
BANANA_NATIVE3DS_DEPENDENCIES = python3
# The stock archive supplies the known legacy profiles, helpers and notices.
# The Korean build embeds the original BX/UX font and publishes it as a shared font.
BANANA_NATIVE3DS_BX_BIN ?=
define BANANA_NATIVE3DS_INSTALL_TARGET_CMDS
	@test -s "$(BANANA_NATIVE3DS_BX_BIN)" || { 		echo "Set BANANA_NATIVE3DS_BX_BIN to the cross-built legacy Pocket Native BX/UX executable (see system/native3ds/README-KR.md)." >&2; exit 1; }
	$(HOST_DIR)/bin/python3 "$(BR2_EXTERNAL_BANANA_PATH)/../system/native3ds/prepare-bx-shared-font.py" --check-binary "$(BANANA_NATIVE3DS_BX_BIN)"
	cp -a $(@D)/usr/. $(TARGET_DIR)/usr/
	$(INSTALL) -m 0755 "$(BANANA_NATIVE3DS_BX_BIN)" "$(TARGET_DIR)/usr/lib/banana/3ds-native/pocket-native"
endef
$(eval $(generic-package))
