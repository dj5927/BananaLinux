################################################################################
#
# retroarch
#
################################################################################

RETROARCH_VERSION = v1.22.2
RETROARCH_SITE = $(call github,libretro,RetroArch,$(RETROARCH_VERSION))
RETROARCH_LICENSE = GPL-3.0+
RETROARCH_LICENSE_FILES = COPYING
RETROARCH_DEPENDENCIES = host-pkgconf alsa-lib libdrm libegl libgles libgbm freetype zlib xz libudev-zero

# The joypad autoconfigs live in libretro's own repository, not in RetroArch's tree; its udev driver reads them from
# joypad_autoconfig_dir. The udev/ set is fetched here and installed below (8BitDo, Xbox and PlayStation pads); the
# RG DS's own pad is Banana's file, which wins. Pinned like the other sources.
RETROARCH_JOYPADS_VERSION = f3b62b847ed21939b668b897b18bbc1defbaae05
RETROARCH_EXTRA_DOWNLOADS = \
	https://github.com/libretro/retroarch-joypad-autoconfig/archive/$(RETROARCH_JOYPADS_VERSION).tar.gz

# RGUI's bitmap fonts (libretro/retroarch-assets rgui/font, ~250 KB): without them RetroArch's menu can't be switched to
# Russian, Belarusian, Ukrainian (patch 0005), Chinese, Japanese, Korean, Polish, Czech, Slovak, Turkish, Hungarian or
# Esperanto (it says "missing fonts" and stays in English). Installed in /usr/share/retroarch/assets, the assets folder
# the shipped retroarch.cfg names. Pinned like the other sources.
RETROARCH_ASSETS_VERSION = d9f969054dc7fbb6fa89519036d2b971e0855b51
RETROARCH_RGUI_FONTS = bitmap10x10_eng.bin bitmap10x10_rus.bin bitmap10x10_chn.bin bitmap10x10_jpn.bin \
	bitmap10x10_kor.bin bitmap6x10_eng.bin bitmap6x10_lse.bin
RETROARCH_EXTRA_DOWNLOADS += $(foreach f,$(RETROARCH_RGUI_FONTS),\
	https://raw.githubusercontent.com/libretro/retroarch-assets/$(RETROARCH_ASSETS_VERSION)/rgui/font/$(f))

# Ozone uses its own theme and the monochrome XMB icons even with XMB
# disabled. Korean/Chinese/RTL Ozone fonts are separate from RGUI's bitmaps.
RETROARCH_OZONE_ASSETS_TARBALL = $(RETROARCH_ASSETS_VERSION).tar.gz
RETROARCH_OZONE_ASSETS_SHA256 = ae16282179bc6c10f8e791349d06415ea94304525f5501a3b4e6aed5444d1865
RETROARCH_EXTRA_DOWNLOADS += https://github.com/libretro/retroarch-assets/archive/$(RETROARCH_OZONE_ASSETS_TARBALL)
# Complete Hangul coverage for Korean menu labels and library filenames.
RETROARCH_OZONE_KOREAN_FONT_VERSION = f8656d9819bfc7754f09a597410c58825a5efcfc
RETROARCH_OZONE_KOREAN_FONT_SHA256 = 76f45ef4a6bcff344c837c95a7dcc26e017e38b5846d5ae0cdcb5b86be2e2d31
RETROARCH_OZONE_KOREAN_OFL_SHA256 = eeacf16032901d0ed0456876ec77b8f0fda6b3fecec7d972f8543eb602e6c30f
RETROARCH_OZONE_KOREAN_FONT_SITE = https://raw.githubusercontent.com/google/fonts/$(RETROARCH_OZONE_KOREAN_FONT_VERSION)/ofl/nanumgothic
RETROARCH_EXTRA_DOWNLOADS += $(RETROARCH_OZONE_KOREAN_FONT_SITE)/NanumGothic-Regular.ttf $(RETROARCH_OZONE_KOREAN_FONT_SITE)/OFL.txt
RETROARCH_OZONE_PATHS = ozone/regular.ttf ozone/bold.ttf ozone/png/* xmb/monochrome/png/* \
	pkg/korean-fallback-font.ttf pkg/chinese-fallback-font.ttf pkg/fallback-font.ttf COPYING

define RETROARCH_OZONE_ASSETS_EXTRACT
	printf '%s  %s\n' '$(RETROARCH_OZONE_ASSETS_SHA256)' \
		'$(RETROARCH_DL_DIR)/$(RETROARCH_OZONE_ASSETS_TARBALL)' | sha256sum -c -
	mkdir -p $(@D)/ozone-assets
	$(call suitable-extractor,$(RETROARCH_OZONE_ASSETS_TARBALL)) \
		$(RETROARCH_DL_DIR)/$(RETROARCH_OZONE_ASSETS_TARBALL) | \
		$(TAR) --wildcards --strip-components=1 -C $(@D)/ozone-assets $(TAR_OPTIONS) - \
		$(foreach f,$(RETROARCH_OZONE_PATHS),'*/$(f)')
endef
RETROARCH_POST_EXTRACT_HOOKS += RETROARCH_OZONE_ASSETS_EXTRACT

# what a handheld with two KMS panels and no display server needs (built and linked for aarch64 with these options)
RETROARCH_CONF_OPTS = --prefix=/usr \
	--disable-x11 --disable-wayland --disable-pulse --disable-oss --disable-jack --disable-qt --disable-vulkan \
	--disable-ffmpeg --disable-sdl --disable-sdl2 --disable-systemd --disable-discord --disable-cdrom \
	--disable-materialui --disable-xmb --enable-ozone --enable-rgui \
	--enable-kms --enable-egl --enable-opengles --enable-opengles3 --enable-alsa --enable-udev --enable-freetype \
	--enable-networking --enable-threads --enable-zlib

define RETROARCH_CONFIGURE_CMDS
	cd $(@D) && $(TARGET_CONFIGURE_OPTS) CROSS_COMPILE="$(TARGET_CROSS)" PKG_CONF_PATH="$(PKG_CONFIG_HOST_BINARY)" \
		CFLAGS="$(TARGET_CFLAGS)" CXXFLAGS="$(TARGET_CXXFLAGS)" LDFLAGS="$(TARGET_LDFLAGS)" \
		./configure $(RETROARCH_CONF_OPTS)
endef

define RETROARCH_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D)
endef

# the autoconfig tarball beside RetroArch's sources (Buildroot only downloads it; it is not extracted by itself)
define RETROARCH_JOYPADS_EXTRACT
	mkdir -p $(@D)/joypads
	$(call suitable-extractor,$(RETROARCH_JOYPADS_VERSION).tar.gz) \
		$(RETROARCH_DL_DIR)/$(RETROARCH_JOYPADS_VERSION).tar.gz | \
		$(TAR) --strip-components=1 -C $(@D)/joypads $(TAR_OPTIONS) -
endef
RETROARCH_POST_EXTRACT_HOOKS += RETROARCH_JOYPADS_EXTRACT

# The RG DS and RG DS Plus joypad: two udev autoconfig folders because the boards need different right-stick binds.
# `autoconfig` is the original RG DS's pad with its right stick; `autoconfig-one-stick` is the Plus's (and N64's)
# copy without the input_r_* lines, generated from the same file so the buttons cannot drift apart. The udev
# autoconfigs for pads people plug in (8BitDo, Xbox and PlayStation; libretro/retroarch-joypad-autoconfig's udev/ set)
# go in both folders: run-retroarch points joypad_autoconfig_dir at one of them, and an external pad must still work.
define RETROARCH_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/retroarch $(TARGET_DIR)/usr/bin/retroarch
	for d in autoconfig autoconfig-one-stick; do \
		mkdir -p $(TARGET_DIR)/usr/share/libretro/$$d/udev; \
	done
	$(INSTALL) -D -m 0644 $(RETROARCH_PKGDIR)/retrogame_joypad.cfg \
		$(TARGET_DIR)/usr/share/libretro/autoconfig/udev/retrogame_joypad.cfg
	sed -e '/^input_r_x_/d' -e '/^input_r_y_/d' $(RETROARCH_PKGDIR)/retrogame_joypad.cfg \
		> $(TARGET_DIR)/usr/share/libretro/autoconfig-one-stick/udev/retrogame_joypad.cfg
	if [ -d $(@D)/joypads/udev ]; then \
		for d in autoconfig autoconfig-one-stick; do \
			find $(@D)/joypads/udev -maxdepth 1 -type f \
				\( -name '8BitDo*' -o -name '*X-Box*' -o -name '*Xbox*' -o -name '*XBOX*' \
				-o -name '*PlayStation*' -o -name '*DualShock*' -o -name '*DualSense*' \
				-o -name '*PS3*' -o -name '*PS4*' -o -name '*PS5*' -o -name '*Sony*' \) \
				-exec $(INSTALL) -m 0644 -t $(TARGET_DIR)/usr/share/libretro/$$d/udev {} + ; \
		done; \
	fi
	mkdir -p $(TARGET_DIR)/usr/lib/libretro
	$(foreach f,$(RETROARCH_RGUI_FONTS),\
		$(INSTALL) -D -m 0644 $(RETROARCH_DL_DIR)/$(f) $(TARGET_DIR)/usr/share/retroarch/assets/rgui/font/$(f)$(sep))
	$(INSTALL) -d $(TARGET_DIR)/usr/share/retroarch/assets/xmb/monochrome
	cp -a $(@D)/ozone-assets/ozone $(@D)/ozone-assets/pkg $(TARGET_DIR)/usr/share/retroarch/assets/
	cp -a $(@D)/ozone-assets/xmb/monochrome/png $(TARGET_DIR)/usr/share/retroarch/assets/xmb/monochrome/
	$(INSTALL) -D -m 0644 $(@D)/ozone-assets/COPYING $(TARGET_DIR)/usr/share/licenses/retroarch-assets/COPYING
	printf '%s  %s\n' '$(RETROARCH_OZONE_KOREAN_FONT_SHA256)' '$(RETROARCH_DL_DIR)/NanumGothic-Regular.ttf' \
		'$(RETROARCH_OZONE_KOREAN_OFL_SHA256)' '$(RETROARCH_DL_DIR)/OFL.txt' | sha256sum -c -
	$(INSTALL) -D -m 0644 $(RETROARCH_DL_DIR)/NanumGothic-Regular.ttf \
		$(TARGET_DIR)/usr/share/retroarch/assets/pkg/korean-fallback-font.ttf
	$(INSTALL) -D -m 0644 $(RETROARCH_DL_DIR)/OFL.txt $(TARGET_DIR)/usr/share/licenses/retroarch-assets/NanumGothic-OFL.txt
	# the version, for Settings > System > About (RetroArch comes with BananaOS's updates; it has no updater of its own on Linux)
	printf '%s\n' '$(patsubst v%,%,$(RETROARCH_VERSION))' > $(TARGET_DIR)/usr/share/retroarch/version
endef

$(eval $(generic-package))
