################################################################################
#
# pocket-native
#
################################################################################

# Pocket Native's handheld program for BananaOS (no games), made by tools/pocket-native/make-runtime.sh from upstream's
# release tag with BananaOS's RG DS Plus toolchain, published as a release asset on JorreFog/pocket-native (Pocket Native's fork:
# the zip the Store's "pocketnative" entry installs too). Bump the version with the Store entry and the .hash.
POCKET_NATIVE_VERSION = 0.6.1
POCKET_NATIVE_SOURCE = pocket-native-bananaos-$(POCKET_NATIVE_VERSION)-aarch64.zip
POCKET_NATIVE_SITE = https://github.com/JorreFog/pocket-native/releases/download/pocketnative-v$(POCKET_NATIVE_VERSION)
POCKET_NATIVE_LICENSE = MIT
POCKET_NATIVE_LICENSE_FILES = LICENSE THIRD_PARTY_LICENSES.txt

define POCKET_NATIVE_EXTRACT_CMDS
	$(UNZIP) -d $(@D)/zip $(POCKET_NATIVE_DL_DIR)/$(POCKET_NATIVE_SOURCE)
	mv $(@D)/zip/pocket-native/* $(@D)/ && rm -rf $(@D)/zip
endef

define POCKET_NATIVE_INSTALL_TARGET_CMDS
	$(INSTALL) -d $(TARGET_DIR)/usr/share/pocket-native
	cp -a $(@D)/pocket-native $(@D)/power.sh $(@D)/titles $(@D)/VERSION $(@D)/SOURCE.txt $(@D)/LICENSE \
		$(@D)/CREDITS.md $(@D)/OFL.txt $(@D)/THIRD_PARTY_LICENSES.txt $(TARGET_DIR)/usr/share/pocket-native/
	chmod 0755 $(TARGET_DIR)/usr/share/pocket-native/pocket-native $(TARGET_DIR)/usr/share/pocket-native/power.sh
endef

# The original release ZIP remains untouched. Korean editions supply the
# locally rebuilt same-engine menu frontend from tools/pocket-native.
POCKET_NATIVE_BANANA_MENU_BIN ?=
ifneq ($(strip $(POCKET_NATIVE_BANANA_MENU_BIN)),)
define POCKET_NATIVE_INSTALL_BANANA_MENU
	test -x "$(POCKET_NATIVE_BANANA_MENU_BIN)"
	sh "$(BR2_EXTERNAL_BANANA_PATH)/../tools/pocket-native/install-banana-menu.sh" "$(TARGET_DIR)" "$(POCKET_NATIVE_BANANA_MENU_BIN)"
endef
POCKET_NATIVE_POST_INSTALL_TARGET_HOOKS += POCKET_NATIVE_INSTALL_BANANA_MENU
endif

# Optional cross-build handoff for the newer official Pocket Native ABI.
# The legacy /usr/lib/banana/3ds-native is installed by banana-native3ds.
# Keep the branded 0.6.1 ABI-7 helper above; never replace its executable.
POCKET_NATIVE_BANANA_REFRESH_DIR ?=
ifneq ($(strip $(POCKET_NATIVE_BANANA_REFRESH_DIR)),)
define POCKET_NATIVE_INSTALL_REFRESH
	test "$$(cat "$(POCKET_NATIVE_BANANA_REFRESH_DIR)/VERSION")" = 0.6.6
	test -x "$(POCKET_NATIVE_BANANA_REFRESH_DIR)/pocket-native"
	$(INSTALL) -d "$(TARGET_DIR)/usr/lib/banana/3ds-native-066"
	cp -a "$(POCKET_NATIVE_BANANA_REFRESH_DIR)/." "$(TARGET_DIR)/usr/lib/banana/3ds-native-066/"
endef
POCKET_NATIVE_POST_INSTALL_TARGET_HOOKS += POCKET_NATIVE_INSTALL_REFRESH
endif

$(eval $(generic-package))
