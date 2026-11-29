BANANA_NTFS_TOOLS_VERSION = 2026.9.28
BANANA_NTFS_TOOLS_SOURCE = ntfs-3g_ntfsprogs-$(BANANA_NTFS_TOOLS_VERSION).tgz
BANANA_NTFS_TOOLS_SITE = https://tuxera.com/opensource
BANANA_NTFS_TOOLS_LICENSE = GPL-2.0+, LGPL-2.0+
BANANA_NTFS_TOOLS_LICENSE_FILES = COPYING COPYING.LIB
BANANA_NTFS_TOOLS_CONF_OPTS = --disable-ntfs-3g --disable-crypto --disable-extras --disable-shared --enable-static --disable-ldconfig

define BANANA_NTFS_TOOLS_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D)/libntfs-3g
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D)/ntfsprogs mkntfs
endef

define BANANA_NTFS_TOOLS_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m755 $(@D)/ntfsprogs/mkntfs $(TARGET_DIR)/usr/sbin/mkntfs
endef

$(eval $(autotools-package))
