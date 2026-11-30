#include "settings.h"
#include "settings_draw.h"
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sys/wait.h>
#include <unistd.h>

namespace banana
{
	using rnds::Color;
	using namespace gamepad;

	namespace
	{
		constexpr const char* padHelper = "/usr/libexec/banana/gamepad-calibration";
		constexpr double sampleMs = 45;
		constexpr unsigned allAxes = 15;
		constexpr const char* buttonName[] = {
			"Up", "Down", "Left", "Right", "A", "B", "X", "Y", "L1", "R1", "L2", "R2", "L3", "R3", "SELECT", "START", "F", "Back"
		};
		static_assert(sizeof buttonName / sizeof *buttonName == Count);
		constexpr const char* directionName[] = {
			"Stick right", "Stick down-right", "Stick down", "Stick down-left",
			"Stick left", "Stick up-left", "Stick up", "Stick up-right"
		};
		static_assert(sizeof directionName / sizeof *directionName == kDirections);
		constexpr int padOptionsY = 96, padOptionPitch = 55, padOptionHeight = 48;
		enum PadOption { Basic, Directional, LeftDead, RightDead, Save, OptionsCount };


		constexpr const char* padSysfs = "/sys/bus/platform/devices/rocknix-singleadc-joypad/";

		bool padRaw(const std::string& path, Axes& raw)
		{
			if (path.empty()) return false;
			std::ifstream in(path);
			Axes next;
			for (int& x : next)
				if (!(in >> x) || x < -kFull || x > kFull) return false;
			raw = next;
			return true;
		}

		bool savePadProfile(const std::string& profile)
		{
			// The profile is a machine-generated list of signed integers. Pass it directly as one argument.
			if (access(padHelper, X_OK) != 0) return false;
			pid_t pid = fork();
			if (pid < 0) return false;
			if (!pid) {
				execl(padHelper, padHelper, "save", profile.c_str(), (char*)nullptr);
				_exit(127);
			}
			int status = 0;
			pid_t r;
			do { r = waitpid(pid, &status, 0); } while (r < 0 && errno == EINTR);
			return r == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0;
		}
	}

	void Settings::openGamepad()
	{
		page = GAMEPAD;
		gamepadView = PAD_TEST;
		gamepadRow = 0;
		gamepadNext = 0;
		gamepadSeen = 0;
		gamepadNotice.clear();
		gamepadFn = false;
		gamepadRawPath = std::string(padSysfs) + "joystick_raw";
		if (access(gamepadRawPath.c_str(), R_OK) != 0) gamepadRawPath.clear();
		gamepadEdit = Profile{};
		gamepadProfileOk = false;
		gamepadDirectionSupported = false;
		gamepadDirectionCapture = DirectionCapture{};
		gamepadNewReach = {};
		gamepadHaveRaw = false;
		if (!gamepadRawPath.empty()) {
			std::ifstream f(gamepadRawPath.substr(0, gamepadRawPath.find_last_of('/') + 1) + "joystick_profile");
			bool custom = false;
			gamepadProfileOk = Profile::read(f, gamepadEdit, custom);
			gamepadHaveRaw = padRaw(gamepadRawPath, gamepadRawAxes);
			std::ifstream capabilities(std::string(padSysfs) + "joystick_profile_version");
			int version = 0;
			gamepadDirectionSupported = (capabilities >> version) && version >= 2;
		}
		gamepadCanSave = gamepadProfileOk && access(padHelper, X_OK) == 0;
		gamepadLast = gamepadSample ? gamepadSample() : Pad{};
	}

	bool Settings::updateGamepad(double t)
	{
		if (t < gamepadNext) return false;
		gamepadNext = t + sampleMs;
		const Pad snap = gamepadSample ? gamepadSample() : Pad{};
		bool changed = snap.down != gamepadLast.down || snap.axes != gamepadLast.axes ||
		               snap.analog != gamepadLast.analog || snap.present != gamepadLast.present;
		gamepadLast = snap;
		gamepadSeen |= snap.down;

		// Don't read sysfs at all on an old kernel; button and analog testing still use Linux input.
		const Axes prev = gamepadRawAxes;
		const bool wasRaw = gamepadHaveRaw;
		gamepadHaveRaw = padRaw(gamepadRawPath, gamepadRawAxes);
		changed |= wasRaw != gamepadHaveRaw || (gamepadHaveRaw && prev != gamepadRawAxes);
		if (gamepadView == PAD_CENTER && gamepadHaveRaw) {
			gamepadCapture.add(gamepadRawAxes);
			if (gamepadCapture.count == kCenterSamples) {
				if (gamepadCapture.stable()) {
					gamepadEdit.center = gamepadCapture.center();
					gamepadCapture = Capture{};
					gamepadView = PAD_RANGE;
				} else {
					gamepadView = PAD_OPTIONS;
					gamepadEdit = gamepadBefore;
					gamepadNotice = "The sticks moved. Set them down and try again.";
				}
			}
			changed = true;
		} else if (gamepadView == PAD_RANGE && gamepadHaveRaw) {
			const auto lo = gamepadCapture.lo, hi = gamepadCapture.hi;
			gamepadCapture.add(gamepadRawAxes);
			changed |= lo != gamepadCapture.lo || hi != gamepadCapture.hi;
		} else if (gamepadView == PAD_DIRECTION_HOLD) {
			const int prevCount = gamepadDirectionCapture.count, prevEstimate = gamepadDirectionCapture.estimate();
			const bool prevAim = gamepadDirectionCapture.aimed;
			if (gamepadHaveRaw) gamepadDirectionCapture.add(gamepadEdit.normalized(gamepadRawAxes, gamepadDirectionStick), gamepadDirectionStep);
			else gamepadDirectionCapture = DirectionCapture{};
			changed |= prevCount != gamepadDirectionCapture.count || prevEstimate != gamepadDirectionCapture.estimate() ||
			           prevAim != gamepadDirectionCapture.aimed;
		}
		return changed;
	}

	Settings::Result Settings::gamepadInput(const InputEvent& e)
	{
		if (e.type != InputEvent::PRESS && e.type != InputEvent::RELEASE) return NONE;
		const bool down = e.type == InputEvent::PRESS;
		const bool newSeen = down && (e.gamepadButton & ~gamepadSeen);
		if (down) gamepadSeen |= e.gamepadButton;
		// Input's analog-to-D-pad compatibility events have no evdev code. Never let a stick being calibrated
		// select settings. Hat directions carry their actual evdev code (see input.cpp).
		if (e.key == Key::MENU) {
			gamepadFn = down;
			return down ? MOVED : NONE;
		}
		if (!down) return NONE;
		if (gamepadFn && e.key == Key::START) return pressGamepad(Key::START);
		if (gamepadFn && e.key == Key::SELECT && gamepadView == PAD_TEST) return pressGamepad(Key::SELECT);
		if (gamepadView == PAD_TEST || e.key == Key::START || e.key == Key::SELECT || !e.code) return newSeen ? MOVED : NONE;
		return pressGamepad(e.key);
	}

	Settings::Result Settings::pressGamepad(Key k)
	{
		if (k == Key::START || (k == Key::B && gamepadView == PAD_TEST)) {
			gamepadFn = false;
			page = LIST;
			return MOVED;
		}
		if (gamepadView == PAD_TEST) {
			if (k != Key::SELECT) return NONE;
			gamepadView = PAD_OPTIONS;
			gamepadRow = 0;
			gamepadNotice.clear();
			return MOVED;
		}
		if (gamepadView == PAD_RESET) {
			if (k == Key::B) { gamepadView = PAD_OPTIONS; return MOVED; }
			if (k != Key::A) return NONE;
			if (!gamepadCanSave || !savePadProfile("0")) {
				gamepadNotice = "Could not restore the factory calibration.";
				gamepadView = PAD_OPTIONS;
				return MOVED;
			}
			openGamepad();
			gamepadNotice = "Factory calibration restored.";
			return MOVED;
		}
		if (gamepadView == PAD_DIRECTION_STICK) {
			if (k == Key::B) { gamepadView = PAD_OPTIONS; return MOVED; }
			if (k == Key::LEFT || k == Key::RIGHT || k == Key::UP || k == Key::DOWN) {
				gamepadDirectionStick = k == Key::RIGHT || k == Key::DOWN;
				return MOVED;
			}
			if (k != Key::A || !gamepadHaveRaw) return NONE;
			gamepadDirectionStep = 0;
			gamepadDirectionCapture = DirectionCapture{};
			gamepadNewReach = {};
			gamepadView = PAD_DIRECTION_HOLD;
			gamepadNotice.clear();
			return MOVED;
		}
		if (gamepadView == PAD_DIRECTION_HOLD) {
			if (k == Key::B) {
				gamepadView = PAD_DIRECTION_STICK;
				gamepadNotice.clear();
				return MOVED;
			}
			if (k != Key::A || !gamepadHaveRaw) return NONE;
			const int reach = gamepadDirectionCapture.estimate();
			if (!reach) {
				gamepadNotice = "Hold the stick steady at its edge until Ready appears.";
				return MOVED;
			}
			gamepadNewReach[gamepadDirectionStep++] = reach;
			gamepadDirectionCapture = DirectionCapture{};
			gamepadNotice.clear();
			if (gamepadDirectionStep == kDirections) {
				gamepadEdit.reach[gamepadDirectionStick] = gamepadNewReach;
				gamepadNotice = "Directional calibration ready. Save to apply it.";
				gamepadView = PAD_OPTIONS;
				gamepadRow = Save;
			}
			return MOVED;
		}
		if (gamepadView == PAD_CENTER || gamepadView == PAD_RANGE) {
			if (k == Key::B) {
				gamepadEdit = gamepadBefore;
				gamepadView = PAD_OPTIONS;
				return MOVED;
			}
			if (k != Key::A || gamepadView != PAD_RANGE) return NONE;
			if (!gamepadHaveRaw || !gamepadCapture.range(gamepadEdit)) {
				gamepadNotice = "Move both sticks fully in all four directions.";
				return MOVED;
			}
			gamepadNotice = gamepadBefore.useReach(0) || gamepadBefore.useReach(1)
				? "Center/range updated. Recalibrate directions if needed."
				: "Calibration ready. Save to apply it.";
			gamepadView = PAD_OPTIONS;
			gamepadRow = Save;
			return MOVED;
		}
		if (k == Key::B) { openGamepad(); return MOVED; }
		if (!gamepadCanSave || !gamepadHaveRaw) return NONE;
		if (k == Key::UP || k == Key::DOWN) {
			gamepadRow = (gamepadRow + (k == Key::UP ? OptionsCount - 1 : 1)) % OptionsCount;
			return MOVED;
		}
		if (k == Key::X) { gamepadView = PAD_RESET; return MOVED; }
		if ((k == Key::LEFT || k == Key::RIGHT) && (gamepadRow == LeftDead || gamepadRow == RightDead)) {
			int& d = gamepadEdit.dead[gamepadRow - LeftDead];
			d = std::clamp(d + (k == Key::LEFT ? -1 : 1), 0, kMaxDead);
			return MOVED;
		}
		if (k != Key::A) return NONE;
		if (gamepadRow == Basic) {
			gamepadBefore = gamepadEdit;
			gamepadCapture = Capture{};
			gamepadNotice.clear();
			gamepadView = PAD_CENTER;
			return MOVED;
		}
		if (gamepadRow == Directional) {
			if (!gamepadDirectionSupported) {
				gamepadNotice = "Directional calibration requires the updated kernel.";
				return MOVED;
			}
			gamepadDirectionStick = 0;
			gamepadView = PAD_DIRECTION_STICK;
			gamepadNotice.clear();
			return MOVED;
		}
		if (gamepadRow != Save) return NONE;
		if (!gamepadEdit.valid() || !savePadProfile(gamepadEdit.serialize())) {
			gamepadNotice = "Could not save calibration. Previous settings kept.";
			return MOVED;
		}
		openGamepad();
		gamepadNotice = "Calibration saved for all emulators.";
		return MOVED;
	}

	Settings::Result Settings::touchGamepad(float x, float y)
	{
		// Only accept a tap within the same control, not a swipe over it.
		if (std::abs(x - downX) > 24 || std::abs(y - downY) > 24) return NONE;
		if (y >= 418 && y <= 466) {
			if (x < 200) return pressGamepad(Key::B);
			if (x > 435) return pressGamepad(gamepadView == PAD_TEST ? Key::SELECT : Key::A);
			if (gamepadView == PAD_OPTIONS) return pressGamepad(Key::X);
		}
		if (gamepadView == PAD_DIRECTION_STICK && x >= 24 && x <= 616 && y >= 154 && y <= 254) {
			gamepadDirectionStick = x >= 320;
			return pressGamepad(Key::A);
		}
		if (gamepadView == PAD_OPTIONS && gamepadCanSave && gamepadHaveRaw && x >= 22 && x <= 618 &&
		    y >= padOptionsY && y < padOptionsY + padOptionPitch * OptionsCount) {
			const int r = (int)(y - padOptionsY) / padOptionPitch;
			if (y >= padOptionsY + r * padOptionPitch + padOptionHeight) return NONE;
			gamepadRow = r;
			if (r == LeftDead || r == RightDead) {
				if (x >= 485) return pressGamepad(x < 551 ? Key::LEFT : Key::RIGHT);
				return MOVED;
			}
			return pressGamepad(Key::A);
		}
		return NONE;
	}

	void Settings::renderGamepad()
	{
		const SPal p = pal(light);
		auto line = [&](const std::string& label, float x, float y, float w, float size, Color c) {
			text(fit(label, true, size, w), true, size, x, y, c);
		};
		auto centered = [&](const std::string& label, float x, float y, float w, float size, Color c) {
			const auto t = fit(label, true, size, w - 8);
			text(t, true, size, x + (w - text(t, true, size, 0, 0, c, false, 0, true)) / 2, y, c);
		};
		auto rect = [&](float x, float y, float w, float h, Color c) { be->fill(X(x), X(y), X(w), X(h), c); };
		const bool directional = gamepadView == PAD_DIRECTION_HOLD;
		const bool editing = gamepadView == PAD_OPTIONS && gamepadHaveRaw && gamepadCanSave;
		be->beginScreen(0);
		box("screen", false, 0, 0, 640, 480);
		line("Analog sticks", 24, 24, 592, 28, p.ink);
		line(directional ? "Raw direction for calibration" : editing ? "Preview of unsaved settings" : "Live output sent to games",
		     25, 61, 590, 17, p.muted);
		for (int i = 0; i < 2; ++i) {
			const float x = i ? 332 : 20, cx = x + 144, cy = 256, half = 85;
			box("slot", false, x, 104, 288, 323);
			centered(i ? "Right stick" : "Left stick", x, 127, 288, 22, p.ink);
			rect(cx - half - 2, cy - half - 2, 174, 174, p.edge);
			rect(cx - half, cy - half, 170, 170, p.screenBg);
			if (editing) {
				const int r = gamepadEdit.dead[i] * half / 100;
				for (int yy = -r; yy <= r; ++yy) {
					const int dx = (int)std::sqrt(r * r - yy * yy);
					rect(cx - dx, cy + yy, 2 * dx + 1, 1, p.bubbleLow);
				}
			}
			rect(cx - half, cy, 170, 1, p.line);
			rect(cx, cy - half, 1, 170, p.line);
			const bool guide = directional && i == gamepadDirectionStick;
			if (guide) {
				const Vector aim = kDirectionVectors[gamepadDirectionStep];
				rect(cx + aim[0] * (half - 8) - 7, cy + aim[1] * (half - 8) - 7, 15, 15, p.line);
			}
			const bool avail = editing || (guide ? gamepadHaveRaw : ((gamepadLast.analog >> (i * 2)) & 3) == 3);
			const auto v = guide ? gamepadEdit.normalized(gamepadRawAxes, i) : editing ? gamepadEdit.preview(gamepadRawAxes, i)
			                     : Vector{gamepadLast.axes[2*i], gamepadLast.axes[2*i+1]};
			if (avail) {
				const float dx = std::clamp(v[0], -kFull, kFull) * (half - 7) / kFull;
				const float dy = std::clamp(v[1], -kFull, kFull) * (half - 7) / kFull;
				rect(cx + dx - 6, cy + dy - 6, 13, 13, p.accent);
				char buf[44];
				snprintf(buf, sizeof buf, "X %+d%%    Y %+d%%", v[0] * 100 / kFull, v[1] * 100 / kFull);
				centered(buf, x, 367, 288, 20, p.ink);
			} else centered("No stick detected", x, 368, 288, 17, p.muted);
		}
		if (!gamepadNotice.empty()) line(gamepadNotice, 24, 447, 592, 16, p.accent);
		be->endScreen();

		be->beginScreen(1);
		box("screen", false, 0, 0, 640, 480);
		line("Gamepad test", 24, 24, 592, 28, p.ink);
		if (gamepadView == PAD_TEST) {
			line("Press any button or move either stick.", 24, 62, 592, 18, p.muted);
			for (int n = 0; n < Count; ++n) {
				const bool down = (gamepadLast.down >> n) & 1u;
				const bool seen = (gamepadSeen >> n) & 1u;
				const bool present = (gamepadLast.present >> n) & 1u;
				const float x = 24 + (n % 6) * 100, y = 120 + (n / 6) * 59;
				box(down ? "pick" : "slot", down, x, y, 91, 50);
				centered(buttonName[n], x, y + 14, 91, 17, down ? p.onPick : seen ? p.accent : present ? p.ink : p.muted);
			}
			line("F + SELECT: Calibration", 24, 326, 592, 18, p.ink);
			line("F + START: Back to settings", 24, 360, 592, 18, p.muted);
		} else if (gamepadView == PAD_OPTIONS) {
			line("Calibrate the built-in sticks for all emulators.", 24, 62, 592, 18, p.muted);
			if (!gamepadCanSave || !gamepadHaveRaw) {
				box("slot", false, 22, 134, 596, 140);
				line("Calibration is unavailable on this device.", 38, 164, 564, 22, p.ink);
				line("You can still test buttons and sticks.", 38, 209, 564, 18, p.muted);
			} else {
				const char* rows[] = { "Calibrate sticks", "Calibrate directions", "Left deadzone", "Right deadzone", "Save and apply" };
				for (int r = 0; r < OptionsCount; ++r) {
					const int y = padOptionsY + padOptionPitch * r;
					const bool selected = r == gamepadRow;
					const Color c = selected ? p.onPick : p.ink;
					box(selected ? "pick" : "slot", selected, 22, y, 596, padOptionHeight);
					line(rows[r], 40, y + 12, 420, 22, c);
					if (r == LeftDead || r == RightDead) {
						arrow(false, 484, y + 18, c);
						arrow(true, 592, y + 18, c);
						centered(std::to_string(gamepadEdit.dead[r-LeftDead]) + "%", 510, y + 12, 67, 22, c);
					}
				}
				line("Inside the deadzone, the stick stays neutral.", 24, 379, 592, 16, p.muted);
			}
		} else if (gamepadView == PAD_DIRECTION_STICK) {
			line("Choose which stick to calibrate.", 24, 62, 592, 19, p.muted);
			for (int i = 0; i < 2; ++i) {
				const bool selected = i == gamepadDirectionStick;
				const float x = i ? 332 : 24;
				box(selected ? "pick" : "slot", selected, x, 154, 284, 100);
				centered(i ? "Right stick" : "Left stick", x, 171, 284, 25, selected ? p.onPick : p.ink);
				centered(gamepadEdit.useReach(i) ? "Custom directions" : "Standard directions", x, 213, 284, 16,
				         selected ? p.onPick : p.muted);
			}
			line("The other stick keeps its current settings.", 24, 291, 592, 17, p.muted);
		} else if (directional) {
			line(gamepadDirectionStick ? "Right stick" : "Left stick", 24, 62, 592, 19, p.muted);
			box("slot", false, 22, 116, 596, 248);
			const std::string step = std::to_string(gamepadDirectionStep + 1) + " / " + std::to_string(kDirections);
			line(step, 40, 140, 115, 21, p.muted);
			line(directionName[gamepadDirectionStep], 160, 135, 435, 27, p.ink);
			line("Push the stick all the way and hold it there.", 40, 194, 560, 18, p.muted);
			rect(40, 242, 560, 22, p.screenBg);
			const int ready = gamepadDirectionCapture.estimate();
			const int fill = ready ? 554 : std::min(515, 554 * gamepadDirectionCapture.count / kReachSamples);
			rect(43, 245, fill, 16, ready ? p.accent : p.line);
			line(ready ? "Ready. Keep holding and press A." : gamepadDirectionCapture.aimed ? "Keep holding steady." :
			     "Aim toward the marked direction on the top screen.", 40, 292, 560, 18, ready ? p.accent : p.muted);
		} else if (gamepadView == PAD_RESET) {
			box("slot", false, 22, 135, 596, 140);
			line("Restore factory calibration?", 38, 166, 564, 24, p.ink);
			line("This removes the custom center, range and deadzones.", 38, 216, 564, 17, p.muted);
		} else {
			box("slot", false, 22, 112, 596, 249);
			const bool center = gamepadView == PAD_CENTER;
			line(center ? "1. Set both sticks down" : "2. Move both sticks to their edges", 38, 142, 564, 23, p.ink);
			line(center ? "Keep them still until the bar fills." : "Turn both sticks all the way around, then press A.", 38, 192, 564, 17, p.muted);
			if (center) {
				rect(40, 255, 560, 22, p.screenBg);
				rect(43, 258, 554 * gamepadCapture.count / kCenterSamples, 16, p.accent);
			} else {
				const int lo = gamepadCapture.count ? 1 : 0;
				for (int a = 0; a < 4; ++a) {
					const int x = 42 + a * 141;
					const bool left = lo && gamepadEdit.center[a] - gamepadCapture.lo[a] >= kSpan;
					const bool right = lo && gamepadCapture.hi[a] - gamepadEdit.center[a] >= kSpan;
					const char* names[] = { "LX", "LY", "RX", "RY" };
					centered(names[a], x, 245, 129, 17, p.ink);
					rect(x + 15, 282, 43, 10, left ? p.accent : p.line);
					rect(x + 71, 282, 43, 10, right ? p.accent : p.line);
				}
			}
		}
		const char* back = gamepadView == PAD_TEST ? "Back" : "Cancel";
		const char* ok = gamepadView == PAD_TEST ? "Calibration" : gamepadView == PAD_RANGE ? "Done" :
			gamepadView == PAD_RESET ? "Restore" : directional ? "Next direction" : "OK";
		if (gamepadView != PAD_TEST) face("B", back, 22, faceWidth("B", back));
		else { box("face", false, 22, 418, 160, 46); centered(back, 22, 430, 160, 17, p.ink); }
		if (gamepadView == PAD_OPTIONS && gamepadHaveRaw && gamepadCanSave) {
			const float w = faceWidth("X", "Factory");
			face("X", "Factory", 320 - w / 2, w);
		}
		if (gamepadView != PAD_CENTER && (gamepadView != PAD_OPTIONS || (gamepadHaveRaw && gamepadCanSave)) &&
		    (!directional || gamepadDirectionCapture.estimate())) {
			if (gamepadView == PAD_TEST) { box("face", false, 458, 418, 160, 46); centered(ok, 458, 430, 160, 17, p.ink); }
			else { const float w = faceWidth("A", ok); face("A", ok, 618 - w, w); }
		}
		be->endScreen();
	}
}
