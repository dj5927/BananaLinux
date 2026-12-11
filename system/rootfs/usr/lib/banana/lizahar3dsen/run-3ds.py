#!/usr/bin/python3
"""BananaOS 용 lizahar3dsen 실행 래퍼 · 프로세스 감시 (a3ds).

DuckStation / EasyEmu 와 같은 규약을 따름:
  - GPU 잠금 (/run/banana/easyemu-gpu.lock): 다른 standalone 에뮬레이터와 동시에 GPU 설정을 바꾸지 않음
  - Vulkan 드라이버: a3ds.ini [video] driver = drivers/ 아래 폴더(또는 zip) 이름, system, 또는 mali.
    mali = BananaOS 에뮬 런타임(/data/banana/easyemu/runtime/<판>)의 Mali 공식 드라이버 (없으면 개인용 묶음의
    lizahar3dsen/mali). 실행하는 동안만 커널 모듈을
    panfrost 에서 mali_kbase 로 바꾸고 (PSP · 드림캐스트와 같은 방식), 화면은 엔진이 DRM 버퍼로 직접 넘김 (A3DS_DRM_PRESENT)
    번들 드라이버: panvk (Mali, 기본), turnip (Adreno). 사용자가 리눅스용 드라이버를 폴더나 zip 으로
    추가하면 인게임 메뉴에서 선택 가능. 사용할 수 없는 드라이버면 panvk 로 폴백
  - 메뉴 명령 (BANANA_RA_CMD FIFO): QUIT 수신 시 종료
  - 꺼 둔 패널 (BANANA_PORT_DARK_BACKLIGHT) 은 종료 시 다시 켬
  - 개발 모드: lizahar3dsen/dev.conf 가 있으면 dev_agent.py 를 읽어 들여, 같은 네트워크의 PC (scripts/dev.py) 가
    새 빌드 올리기 · 게임 멈추기 · 다시 켜기 · 로그 가져오기를 할 수 있게 함. 에뮬이 끝나도 PC 의 명령을 기다림
로그: /data/banana/logs/lizahar3dsen.log (이전 실행 로그는 lizahar3dsen.1.log)
"""
import fcntl, importlib.util, json, os, re, select, signal, stat, subprocess, sys, threading, time
from pathlib import Path
import tarfile

A = Path(os.environ["BANANA_LIZAHAR_APP"])
ASSETS = Path(os.environ["BANANA_LIZAHAR_ASSETS"])
DATA = Path("/data")
RUN = Path("/run/banana")
ENGINE = ASSETS / "bin/lizahar3dsen"
LOGS = DATA / "banana/logs"


def ini_value(section, key, default):
    """a3ds.ini 에서 키 하나의 값을 읽음 (; 와 # 이후는 주석)"""
    cur = None
    try:
        for line in (A / "a3ds.ini").read_text(encoding="utf-8").splitlines():
            line = line.split(";")[0].split("#")[0].strip()
            if line.startswith("[") and line.endswith("]"):
                cur = line[1:-1].strip()
            elif cur == section and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == key and v.strip():
                    default = v.strip()
    except OSError:
        pass
    return default


def game_ini(rom):
    """게임별 설정 파일 (프론트엔드와 같은 규칙: games/<롬 파일 이름(확장자 제외)>.ini)"""
    return A / "games" / (Path(rom).stem + ".ini")


def ini_get_at(path, section, key):
    """설정 파일 path 의 [section] key 값 (없으면 None)"""
    cur, found = None, None
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            line = line.split(";")[0].split("#")[0].strip()
            if line.startswith("[") and line.endswith("]"):
                cur = line[1:-1].strip()
            elif cur == section and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == key and v.strip():
                    found = v.strip()
    except OSError:
        pass
    return found


def ini_put_at(path, section, key, value):
    """설정 파일 path 의 [section] key 를 value 로 (파일 · 섹션 · 키가 없으면 만듦)"""
    path = Path(path)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = ["; lizahar3dsen 게임별 설정. 이 파일을 지우면 a3ds.ini 의 전체 설정을 사용"]
    cur, sec_at, end = None, None, None
    for i, line in enumerate(lines):
        t = line.strip()
        if t.startswith("[") and t.endswith("]"):
            if cur == section:
                end = i
            cur = t[1:-1].strip()
            if cur == section:
                sec_at = i
        elif cur == section and "=" in t and t.split("=", 1)[0].strip() == key:
            lines[i] = "%s = %s" % (key, value)
            break
    else:
        if sec_at is None:
            lines += ["", "[%s]" % section, "%s = %s" % (key, value)]
        else:
            lines.insert(end if end is not None else len(lines), "%s = %s" % (key, value))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def setting(rom, section, key, default):
    """이 게임에서 쓰이는 값: 게임별 설정 → a3ds.ini → 기본값"""
    v = ini_get_at(game_ini(rom), section, key)
    return v if v is not None else ini_value(section, key, default)


# 충돌한 기능 → 이 게임에서 끌 설정과 알림에 쓸 이름 (common/a3ds_feature.h 의 FeatureName 과 같은 이름)
FEATURE_NAMES = {
    "list_repeat": "같은 목록 다시 안 그리기",
    "shader_jit": "셰이더 JIT",
    "cpu_jit": "CPU 번역 지름길",
    "native": "네이티브 실행",
    "driver": "Mali 공식 드라이버",
}


def cpu_ladder(rom):
    """CPU 지름길을 한 단계 끄는 값: 전부 켬(1) → 직접 변환 끔(4) → 전부 끔(0). 더 끌 것이 없으면 None"""
    cur = setting(rom, "graphics", "host_mmu", "1")
    return "0" if cur == "4" else None if cur == "0" else "4"


def auto_guard(rom, user, msg):
    """지난 실행의 충돌 · 멈춤 기록(프론트엔드가 씀)을 읽어 그 원인이 된 기능만 이 게임 설정에서 끔.
    다른 게임 · 다른 기능은 그대로. 되돌리려면 메뉴에서 게임 설정을 지우면 됨"""
    if os.environ.get("A3DS_NO_AUTOGUARD"):
        return
    gi = game_ini(rom)
    done = []
    crash, hang = user / "last-crash.txt", user / "last-hang.txt"
    if crash.exists():
        info = {}
        try:
            for line in crash.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    info[k.strip()] = v.strip()
            crash.unlink()
        except OSError:
            pass
        feat = info.get("feature", "none")
        msg("충돌 기록: 기능 %s, 스레드 %s, 신호 %s" % (feat, info.get("thread", "?"), info.get("signal", "?")))
        if feat == "list_repeat":
            off = [x for x in (setting(rom, "graphics", "rf_off", "") or "").split(",") if x]
            if "list_repeat" not in off:
                ini_put_at(gi, "graphics", "rf_off", ",".join(off + ["list_repeat"]))
                done.append(feat)
        elif feat == "shader_jit" and setting(rom, "graphics", "use_shader_jit", "1") != "0":
            ini_put_at(gi, "graphics", "use_shader_jit", "0")
            done.append(feat)
        elif feat == "native" and setting(rom, "graphics", "use_native_execution", "1") != "0":
            ini_put_at(gi, "graphics", "use_native_execution", "0")
            done.append(feat)
        elif feat == "cpu_jit":
            nxt = cpu_ladder(rom)
            if nxt is not None:
                ini_put_at(gi, "graphics", "host_mmu", nxt)
                done.append(feat)
        elif feat == "driver" and setting(rom, "video", "driver", "mali") == "mali":
            ini_put_at(gi, "video", "driver", "panvk")
            done.append(feat)
    if hang.exists():
        try:
            hang.unlink()
        except OSError:
            pass
        nxt = cpu_ladder(rom)
        msg("멈춤 기록: CPU 지름길 %s" % ("한 단계 끔 (host_mmu %s)" % nxt if nxt else "을 더 끌 것이 없음"))
        if nxt is not None:
            ini_put_at(gi, "graphics", "host_mmu", nxt)
            done.append("cpu_jit")
    if done:
        names = ", ".join(FEATURE_NAMES.get(f, f) for f in done)
        text = "지난번 문제로 이 게임에서 %s 을(를) 껐습니다 (메뉴 > 게임 설정 삭제로 되돌림)" % names
        msg("자동 회피: " + text + " → " + str(gi))
        try:
            (user / "notice.txt").write_text(text + "\n", encoding="utf-8")
        except OSError:
            pass


def ini_set(section, key, value):
    """a3ds.ini 의 [section] key 값을 바꿈 (줄이 없으면 그대로 둠)"""
    path = A / "a3ds.ini"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    cur = None
    for i, line in enumerate(lines):
        t = line.strip()
        if t.startswith("[") and t.endswith("]"):
            cur = t[1:-1].strip()
        elif cur == section and "=" in t and t.split("=", 1)[0].strip() == key:
            lines[i] = "%s = %s" % (key, value)
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return True
    return False


def is_android_so(path):
    """안드로이드(bionic) 용으로 빌드된 .so 인지 판정: glibc 의 libc.so.6 대신 libc.so 를 링크하는지 확인"""
    try:
        data = path.read_bytes()
    except OSError:
        return False
    return b"libc.so\x00" in data and b"libc.so.6" not in data


def find_driver(name, msg):
    """drivers/<이름>/ (또는 <이름>.zip) 에서 Vulkan ICD json 을 찾음.
    없으면 .so 로부터 생성. 반환값: (json 경로 또는 None, 드라이버 디렉터리, 사용 불가 사유)"""
    if name == "system":
        return None, None, "system"
    if not re.fullmatch(r"[A-Za-z0-9._ +-]+", name or ""):
        return None, None, "이름이 이상함"
    base = A / "drivers"
    d = base / name
    if not d.exists() and (ASSETS / "drivers" / name).is_dir():
        d = ASSETS / "drivers" / name
    z = base / (name + ".zip")
    if not d.is_dir() and z.is_file():
        import zipfile
        try:
            with zipfile.ZipFile(z) as zf:
                for m in zf.namelist():
                    if m.startswith("/") or ".." in Path(m).parts:
                        return None, None, "zip 안의 경로가 이상함"
                zf.extractall(d)
            msg("드라이버 zip 압축 해제: " + str(z))
        except (OSError, zipfile.BadZipFile) as e:
            return None, None, "zip 을 못 풂: %r" % e
    if not d.is_dir():
        return None, None, "drivers/%s 가 없음" % name
    # 하위 폴더 하나만 있으면 그 안을 탐색 (zip 이 상위 폴더째 압축된 경우)
    subs = [p for p in d.iterdir() if p.is_dir()]
    files = [p for p in d.iterdir() if p.is_file()]
    if not files and len(subs) == 1:
        d = subs[0]
    for j in sorted(d.glob("*.json")):
        try:
            if "ICD" in json.loads(j.read_text()):
                so = d / json.loads(j.read_text())["ICD"].get("library_path", "")
                if so.is_file() and is_android_so(so):
                    return None, None, "안드로이드용 드라이버라 리눅스에서 못 씀"
                return j, d, ""
        except (OSError, ValueError):
            continue
    # 안드로이드 adrenotools 패키지(meta.json 의 libraryName) 또는 단일 .so
    so = None
    meta = d / "meta.json"
    if meta.is_file():
        try:
            so = d / json.loads(meta.read_text()).get("libraryName", "")
        except (OSError, ValueError):
            so = None
    if not so or not so.is_file():
        sos = sorted(d.glob("*.so*"))
        so = sos[0] if sos else None
    if not so:
        return None, None, "드라이버 .so 가 없음"
    if is_android_so(so):
        return None, None, "안드로이드용 드라이버라 리눅스에서 못 씀"
    j = d / "a3ds_icd.json"
    j.write_text(json.dumps({"file_format_version": "1.0.1",
                             "ICD": {"library_path": "./" + so.name, "api_version": "1.3.0"}}, indent=4))
    msg("ICD json 생성: " + str(j))
    return j, d, ""


MALI_FILES = ("mali_kbase.ko", "lib/libmali.so.1", "lib/libMaliVulkan.so.1", "lib/mali.json")


def find_mali(msg):
    """Mali 공식 드라이버를 찾음. BananaOS 에뮬 런타임(가장 새 판)을 먼저 보고, 없거나 이 커널용이 아니면
    묶음에 든 것(lizahar3dsen/mali, 같은 모양: mali_kbase.ko · lib/)을 씀. 반환: 런타임 폴더 또는 None"""
    try:
        dirs = sorted(p for p in Path("/data/banana/easyemu/runtime").iterdir() if p.is_dir())
    except OSError:
        dirs = []
    banana = [d for d in dirs if all((d / f).is_file() for f in MALI_FILES)]
    places = list(reversed(banana)) + ([A / "mali"] if all((A / "mali" / f).is_file() for f in MALI_FILES) else [])
    for d in places:
        try:
            magic = re.search(rb"vermagic=([^\0]+)", (d / "mali_kbase.ko").read_bytes())
        except OSError as e:
            msg("Mali 커널 모듈을 못 읽음 (%s): %r" % (d, e))
            continue
        if magic and magic[1].split()[0].decode() == os.uname().release:
            msg("Mali 공식 드라이버: %s" % d)
            return d
        msg("Mali 커널 모듈이 이 커널(%s)용이 아님: %s" % (os.uname().release, d))
    return None


def install_offline_mali(msg, cancelled, data=Path("/data"),
                         share=Path("/usr/share/banana"),
                         helper=Path("/usr/libexec/banana/easyemu-supervisor.py")):
    """Reuse the firmware-pinned EasyEmu archive; never fetch from the network.

    Called under the shared EasyEmu GPU lock, which also serializes its installer.
    This changes the shared runtime only, not any game data or config.
    """
    sys.path.insert(0, str(helper.parent))
    try:
        spec = importlib.util.spec_from_file_location("banana_easyemu_runtime", helper)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        manifest = json.loads((share / "easyemu/bundle.json").read_text())
        msg("Preparing the bundled Mali runtime for 3DS")
        return mod.install_bundle(data, manifest, msg, cancelled=cancelled,
                                  bundle_dir=share / "offline-runtimes",
                                  allow_download=False)
    except (OSError, RuntimeError, ValueError, KeyError, ImportError, tarfile.TarError) as exc:
        msg("Offline Mali runtime unavailable: %r" % (exc,))
        return None
    finally:
        sys.path.pop(0)


LOG_SAME_MAX = 50              # 같은 줄(시각 제외)은 이만큼만 기록하고 그 뒤로는 생략
LOG_SIZE_MAX = 64 * 1024 * 1024  # 로그 파일 최대 크기 (넘으면 a3ds: 줄만 기록)
ANSI = re.compile(rb"\x1b\[[0-9;]*m")
STAMP = re.compile(rb"^\[ *[0-9.]+\] ")


def pump_log(src, log):
    """엔진 출력을 로그 파일로 옮김. 게임이 멈춰 같은 오류를 끝없이 찍어도 로그가 커지지 않게 거름"""
    seen = {}
    size = 0
    capped = False
    for line in iter(src.readline, b""):
        ours = line.startswith(b"a3ds:") or b"a3ds:" in line[:24]
        key = STAMP.sub(b"", ANSI.sub(b"", line)).strip()
        if not ours:
            n = seen.get(key, 0) + 1
            if len(seen) > 20000:
                seen.clear()
            seen[key] = n
            if n > LOG_SAME_MAX:
                continue
            if n == LOG_SAME_MAX:
                line = line.rstrip(b"\n") + " (같은 줄 %d번째, 이후 생략)\n".encode() % n
            if capped:
                continue
        log.write(line)
        size += len(line)
        if not capped and size > LOG_SIZE_MAX:
            capped = True
            log.write(("로그가 %dMB 를 넘어 이후에는 a3ds: 줄만 기록\n" % (LOG_SIZE_MAX >> 20)).encode())
    src.close()


def main(rom):
    LOGS.mkdir(parents=True, exist_ok=True)
    logpath = LOGS / "lizahar3dsen.log"
    if logpath.exists():
        os.replace(logpath, LOGS / "lizahar3dsen.1.log")
    log = open(logpath, "ab", buffering=0)

    def msg(s):
        log.write((time.strftime("%Y-%m-%d %H:%M:%S") + " [A3DS] " + str(s) + "\n").encode("utf-8", "replace"))

    stopped = False
    child = None
    fifo_fd = None
    lockfd = None
    freq = Path("/sys/class/devfreq/fde60000.gpu")
    saved = {}
    removed = loaded = False
    tried_offline_mali = False

    def stop(sig, frame):
        nonlocal stopped
        stopped = True

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, stop)

    def mali_off():
        """Mali 모듈을 내리고 panfrost 와 GPU 클럭 설정을 되돌림"""
        nonlocal removed, loaded
        if loaded:
            for _ in range(10):
                if not Path("/sys/module/mali_kbase").exists() or gpu("rmmod", "mali_kbase") == 0:
                    break
                time.sleep(0.25)
            loaded = False
        if removed:
            if Path("/sys/module/mali_kbase").exists():
                msg("오류: Mali 가 아직 사용 중이라 panfrost 를 다시 로드하지 않음")
            else:
                gpu("modprobe", "panfrost")
                for name, value in saved.items():
                    try:
                        (freq / name).write_text(value)
                    except OSError as e:
                        msg("GPU 설정 복원 실패: %s" % e)
                removed = False

    def mali_on(runtime):
        """panfrost 를 내리고 Mali 모듈을 올림. 반환: (ICD json, 라이브러리 폴더) 또는 None"""
        nonlocal removed, loaded
        if not loaded:
            if Path("/sys/module/mali_kbase").exists():
                msg("Mali 를 다른 에뮬이 쓰고 있음")
                return None
            for name in ("max_freq", "min_freq", "governor"):
                try:
                    saved[name] = (freq / name).read_text().strip()
                except OSError:
                    pass
            if Path("/sys/module/panfrost").exists():
                if gpu("rmmod", "panfrost") != 0:
                    return None
                removed = True
            if gpu("insmod", str(runtime / "mali_kbase.ko")) != 0:
                mali_off()
                return None
            loaded = True
            if not Path("/dev/mali0").exists():
                msg("Mali 장치(/dev/mali0)가 생기지 않음")
                mali_off()
                return None
            for path, value in ((freq / "governor", "performance"),
                                (Path("/sys/devices/platform/fde60000.gpu/power_policy"),
                                 os.environ.get("A3DS_MALI_POWER") or ini_value("video", "mali_power", "always_on"))):
                try:
                    path.write_text(value)
                except OSError as e:
                    msg("GPU 설정 실패 %s: %s" % (path, e))
        # 런타임의 lib 폴더에는 다른 라이브러리(SDL 등)도 있으므로 Mali 것만 따로 모아 씀 (카드는 링크를 못 만드므로 /run)
        d = RUN / "liz-mali"
        d.mkdir(parents=True, exist_ok=True)
        for f in ("libmali.so.1", "libmali-hook.so.1", "libMaliVulkan.so.1"):
            link = d / f
            try:
                if link.is_symlink() or link.exists():
                    link.unlink()
                link.symlink_to(runtime / "lib" / f)
            except OSError as e:
                msg("Mali 라이브러리 연결 실패: %s" % e)
                return None
        (d / "mali.json").write_text((runtime / "lib/mali.json").read_text())
        return d / "mali.json", d

    def gpu(*args):
        try:
            rc = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, timeout=15).returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            msg("GPU 명령 실패: %r" % e)
            return 1
        msg("GPU 명령 %s => %d" % (" ".join(map(str, args)), rc))
        return rc

    dev = None
    try:
        if not Path(rom).is_file():
            raise RuntimeError("게임 파일이 없음: " + rom)
        RUN.mkdir(parents=True, exist_ok=True)
        lockfd = os.open(RUN / "easyemu-gpu.lock", os.O_CREAT | os.O_RDWR | os.O_CLOEXEC, 0o600)
        fcntl.flock(lockfd, fcntl.LOCK_EX | fcntl.LOCK_NB)

        env = os.environ.copy()
        for k in ("LD_PRELOAD", "LD_LIBRARY_PATH", "VK_ICD_FILENAMES", "VK_DRIVER_FILES"):
            env.pop(k, None)
        env.update(XDG_RUNTIME_DIR="/run", SDL_AUDIODRIVER="alsa", SDL_VIDEODRIVER="dummy",
                   HOME=str(A / "user"))
        # RG DS 기본값: 위 패널 커넥터와 아래 패널 터치 장치 (BananaDS 와 같은 값)
        env.setdefault("BANANA_TOP", "DSI-2")
        env.setdefault("BANANA_TOUCH", "fe5e0000.i2c")

        # 네이티브 실행(NCE)용: 커널이 32비트 ARM 프로그램을 실행하는지 probe32 (바로 끝나는 32비트 프로그램)로 확인
        probe, runner = ASSETS / "bin/probe32", ASSETS / "bin/libnce_runner.so"
        if probe.is_file() and runner.is_file():
            try:
                ok32 = subprocess.run([str(probe)], timeout=5).returncode == 0
            except (OSError, subprocess.TimeoutExpired) as e:
                ok32 = False
                msg("32비트 실행 확인 실패: %r" % e)
            msg("32비트 ARM 프로그램 실행: %s" % ("됨 (네이티브 실행 가능)" if ok32 else "안 됨 (JIT 으로 실행)"))
            if ok32:
                env["A3DS_PROP_RO_PRODUCT_CPU_ABILIST32"] = "armeabi-v7a"
        base_env = env
        driver = os.environ.get("A3DS_DRIVER") or setting(rom, "video", "driver", "mali")

        fifo = os.environ.get("BANANA_RA_CMD")
        if fifo:
            fifo_fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
            if not stat.S_ISFIFO(os.fstat(fifo_fd).st_mode):
                os.close(fifo_fd)
                fifo_fd = None
        lease = os.environ.get("BANANA_DRM_LEASE_FD")
        passed = (int(lease),) if lease else ()
        msg("게임 " + rom + " lease=" + str(bool(lease)))
        if stopped:
            return 0
        # 엔진: azahar-rf (SKULL 과 같은 엔진)
        engine_name = "rf"
        engine = ENGINE
        # 엔진 설정 · 셰이더 캐시 디렉터리 (이전 Nano 기반 빌드는 user/ 를 사용). 게임 세이브 데이터(data) 는 별도
        user = A / "user-rf"
        user.mkdir(parents=True, exist_ok=True)
        env["HOME"] = str(user)
        env["MESA_SHADER_CACHE_DIR"] = str(user / "mesa_cache")
        msg("엔진: " + engine_name + " (" + str(engine) + ")")
        # 고른 드라이버로 시작하자마자 실패하면 (다른 GPU 용 드라이버 등) panvk 로 한 번 더 실행하고 설정도 되돌림.
        # 그렇지 않으면 메뉴를 열 수 없어 드라이버를 되돌릴 방법이 없음
        attempt = 0
        while True:
            attempt += 1
            env = dict(base_env)
            remote_stop = False
            if dev:
                # PC 가 정한 롬 · 환경 변수 · 드라이버 (a3ds.ini 를 올렸을 수 있으므로 다시 읽음)
                env.update(dev.env)
                if dev.rom and Path(dev.rom).is_file():
                    rom = dev.rom
                if attempt == 1 or dev.state == "idle":
                    driver = os.environ.get("A3DS_DRIVER") or setting(rom, "video", "driver", "mali")
                msg("개발 모드: 실행 %s %s" % (rom, dev.env))
            if driver != "mali":
                mali_off()
            got = None
            fallback = ""
            if driver == "mali":
                runtime = find_mali(msg)
                if runtime is None and not tried_offline_mali:
                    tried_offline_mali = True
                    if install_offline_mali(msg, lambda: stopped) is not None:
                        runtime = find_mali(msg)
                if stopped:
                    return 0
                got = mali_on(runtime) if runtime else None
                if got is None:
                    msg("Mali 공식 드라이버를 쓸 수 없음, panvk 로 실행")
                    mali_off()
                    driver = "panvk" if (ASSETS / "drivers" / "panvk").is_dir() else "system"
                    # 화면에 알림 (프론트엔드가 게임이 뜬 뒤 잠깐 보여 주고 FPS 표시의 드라이버 이름을 빨갛게)
                    fallback = ("Mali 드라이버 없음, PanVK 로 실행 중 (느림)" if runtime is None
                                else "Mali 드라이버를 못 켬, PanVK 로 실행 중 (느림)")
            if got is not None:
                icd, ddir, why = got[0], got[1], ""
                env["A3DS_DRM_PRESENT"] = "1"
            else:
                icd, ddir, why = find_driver(driver, msg)
            if icd is None and driver != "system":
                msg("드라이버 %s 을(를) 쓸 수 없음 (%s), panvk 로 실행" % (driver, why))
                driver = "panvk" if (ASSETS / "drivers" / "panvk").is_dir() else "system"
                icd, ddir, why = find_driver(driver, msg)
            # 프론트엔드의 FPS 표시에 붙일 드라이버 이름
            env["A3DS_DRIVER_LABEL"] = ("Mali" if got is not None else "PanVK" if driver == "panvk"
                                        else "기기 Vulkan" if driver == "system" else driver)
            if fallback:
                env["A3DS_DRIVER_FALLBACK"] = fallback
            if driver == "system":
                msg("드라이버: 기기 OS 의 Vulkan")
            elif icd is None:
                raise RuntimeError("Vulkan 드라이버를 찾지 못함: " + why)
            else:
                # 번들 Vulkan 로더(lib) + 드라이버 디렉터리
                env.update(LD_LIBRARY_PATH=str(ASSETS / "lib") + ":" + str(ddir), VK_ICD_FILENAMES=str(icd),
                           VK_DRIVER_FILES=str(icd), PAN_I_WANT_A_BROKEN_VULKAN_DRIVER="1")
                msg("드라이버: %s (%s)" % (driver, icd))
            started = time.monotonic()
            child = subprocess.Popen([str(engine), "-c", str(A / "a3ds.ini"), "-u", str(user),
                                      "-d", os.environ["BANANA_LIZAHAR_DATA"], rom],
                                     cwd=str(ASSETS), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     start_new_session=True, pass_fds=passed)
            pump = threading.Thread(target=pump_log, args=(child.stdout, log), daemon=True)
            pump.start()
            if dev:
                dev.state = "running"
                dev.pid = child.pid
            buf = b""
            while child.poll() is None and not stopped:
                if dev and dev.take_stop():
                    remote_stop = True
                    msg("개발 모드: PC 의 요청으로 에뮬을 멈춤")
                    try:
                        os.killpg(child.pid, signal.SIGTERM)
                        child.wait(timeout=8)
                    except (ProcessLookupError, subprocess.TimeoutExpired):
                        try:
                            os.killpg(child.pid, signal.SIGKILL)
                            child.wait(timeout=2)
                        except (ProcessLookupError, subprocess.TimeoutExpired):
                            pass
                    break
                if fifo_fd is None:
                    time.sleep(0.1)
                    continue
                if select.select([fifo_fd], [], [], 0.1)[0]:
                    try:
                        buf += os.read(fifo_fd, 4096)
                    except BlockingIOError:
                        pass
                    lines = buf.split(b"\n")
                    buf = lines.pop()[-4096:]
                    for line in lines:
                        if line.strip() == b"QUIT":
                            stopped = True
            if child.poll() is None:
                break
            pump.join(timeout=5)
            msg("종료 코드 %d" % child.returncode)
            if dev and dev.env.get("A3DS_NO_AUTOGUARD"):
                # 개발 모드 시험: 자동 회피를 하지 않고, 이 실행의 충돌 · 멈춤 기록도 지움 (손으로 켤 때 영향 없게)
                for f in ("last-crash.txt", "last-hang.txt"):
                    try:
                        (user / f).unlink()
                    except OSError:
                        pass
            else:
                auto_guard(rom, user, msg)
            quick = time.monotonic() - started < 20
            if (not dev and attempt == 1 and not stopped and child.returncode != 0 and quick
                    and driver != "panvk"):
                msg("드라이버 %s 로 바로 실패해 panvk 로 다시 실행하고 설정도 panvk 로 되돌림" % driver)
                ini_set("video", "driver", "panvk")
                driver = "panvk" if (ASSETS / "drivers" / "panvk").is_dir() else "system"
                continue
            # 개발 모드: PC 가 멈췄거나, 기다리기(hold)가 켜져 있거나, PC 가 접속한 실행이 비정상 종료했으면 다음 명령을
            # 기다림. 그 밖에는 (기기에서 F + START 로 끈 경우, PC 가 접속한 적 없는 실행이 죽은 경우) 평소처럼 끝냄
            if dev and not stopped and (remote_stop or dev.hold or (child.returncode != 0 and dev.requests > 0)):
                if dev.wait_command(lambda: stopped):
                    continue
            break
        return 0
    except Exception as e:
        msg("오류 %r" % e)
        return 1
    finally:
        if child is not None and child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGTERM)
                child.wait(timeout=8)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait(timeout=2)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    pass
        if fifo_fd is not None:
            os.close(fifo_fd)
        mali_off()
        if lockfd is not None:
            os.close(lockfd)
        bl = os.environ.get("BANANA_PORT_DARK_BACKLIGHT", "")
        if re.fullmatch(r"/sys/class/backlight/[^/]+", bl):
            try:
                Path("/run/banana/panel-off").unlink(missing_ok=True)
                (Path(bl) / "bl_power").write_text("0")
            except OSError:
                pass


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
