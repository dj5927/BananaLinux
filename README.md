<p align="center">
  <img src="docs/img/readme/banner.png" width="100%" alt="RG DS Plus의 BananaOS. 위 화면에는 플레이 통계, 아래 화면에는 게임기 목록">
</p>

# BananaOS

**한국어** · [English](README.en.md)

## BananaOS 한국어판

[최신 정식판 다운로드](https://github.com/dj5927/BananaLinux/releases/latest) · [전체 릴리스](https://github.com/dj5927/BananaLinux/releases) · [한국어 사용 설명서](https://github.com/dj5927/BananaLinux/wiki) · [English User Guide](https://github.com/dj5927/BananaLinux/wiki/English-User-Guide)

RG DS와 RG DS Plus 중 사용 중인 기기에 맞는 **한국어판 설치 이미지**를 받으세요. SD 카드로 처음 설치하거나 내장 eMMC에 설치하는 방법, OTA 업데이트는 [사용 설명서](https://github.com/dj5927/BananaLinux/wiki)를 확인하세요.

---

아래는 [JorreFog의 원본 BananaOS](https://github.com/JorreFog/BananaLinux) README를 한국어로 옮긴 내용입니다. 아래의 원본 다운로드, 버전별 변경 내역, 설치 절차는 한국어판 배포와 별개입니다.

Anbernic RG DS와 RG DS Plus를 위한 경량 리눅스입니다.

픽셀 아트 메뉴와 두 가지 DS 에뮬레이터를 갖추고, 휴대기의 듀얼 화면과 덮개 조작에 맞춰 설계했습니다. 게임을 넣고 에뮬레이터를 선택하면 바로 플레이할 수 있습니다.

<p align="center">
  <a href="https://bananaos-cfw.dev">원본 웹사이트</a> ·
  <a href="https://github.com/JorreFog/BananaLinux/releases/tag/v0.5.0">원본 다운로드</a> ·
  <a href="#get-it">원본 설치</a> ·
  <a href="#new-in-0-5-3-6">원본 변경 내역</a> ·
  <a href="#seen-on-youtube">영상</a> ·
  <a href="#status">알려진 문제</a> ·
  <a href="https://jorrefog.github.io/BananaLinux/save-mover/">세이브 옮기기</a> ·
  <a href="https://discord.gg/3wf73cK2Qq">Discord</a>
</p>

<p align="center">
  <a href="https://github.com/JorreFog/BananaLinux/releases"><img src="https://img.shields.io/github/v/release/JorreFog/BananaLinux?include_prereleases&style=for-the-badge&label=release&color=F0B429&labelColor=17161C" alt="원본 최신 릴리스"></a>
  <a href="https://github.com/JorreFog/BananaLinux/releases"><img src="https://img.shields.io/github/downloads/JorreFog/BananaLinux/total?style=for-the-badge&label=downloads&color=234346&labelColor=17161C" alt="원본 다운로드 수"></a>
  <a href="https://bananaos-cfw.dev"><img src="https://img.shields.io/badge/website-bananaos--cfw.dev-F1EDE2?style=for-the-badge&labelColor=17161C" alt="웹사이트: bananaos-cfw.dev"></a>
  <img src="https://img.shields.io/badge/handhelds-RG%20DS%20%C2%B7%20RG%20DS%20Plus-F1EDE2?style=for-the-badge&labelColor=17161C" alt="RG DS 및 RG DS Plus용">
  <a href="https://discord.gg/3wf73cK2Qq"><img src="https://img.shields.io/badge/discord-join-F0B429?style=for-the-badge&logo=discord&logoColor=F1EDE2&labelColor=17161C" alt="Discord"></a>
</p>

> [!WARNING]
> **원본 BananaOS 0.5.3.6 베타 안내.** 0.5.0 카드 이미지로 설치한 다음, 설정 › 시스템 › 업데이트에서 Wi-Fi로 업데이트하는 버전입니다. 설치 전에 [알려진 문제](#status)를 읽어 주세요. 문제가 생기면 [docs/FIRST-BOOT.md](docs/FIRST-BOOT.md)에서 제보할 때 첨부할 로그를 확인할 수 있습니다.

<a id="what-it-is"></a>
<img src="docs/img/readme/h-what.png" width="100%" alt="">

## BananaOS 소개

BananaOS는 RG DS와 RG DS Plus에 맞춰 만든 리눅스 시스템입니다. Buildroot, [ROCKNIX](https://rocknix.org)의 하드웨어 지원을 적용한 리눅스 커널, BusyBox init, 두 화면 전용 인터페이스를 사용합니다. 시스템 이미지는 읽기 전용이며, 게임과 세이브 및 설정은 별도의 exFAT 파티션에 저장됩니다.

전원을 켜면 바로 메뉴가 열립니다. 게임을 실행할 때는 화면, 입력, 오디오 리소스를 게임에 넘기고, 덮개를 닫으면 플레이가 일시 정지됩니다. Wi-Fi 업데이트는 다른 시스템 슬롯에 설치되므로 재시작 한 번으로 이전 버전으로 돌아갈 수 있습니다. 원본 메뉴는 영어, 중국어 간체(简体中文, Majirefy), 러시아어(Русский, Vladislav (LVD) 및 Ruslan (Nestrahoff)), 이탈리아어(Italiano, Olympicus), 핀란드어(Suomi, HANHITSI), 스페인어(Español, Pixelado Dev)를 지원합니다.

<p align="center">
  <img src="docs/img/readme/stats.png" width="100%" alt="전원 버튼에서 메뉴까지 9.8초, BananaDS 12.6% 성능 향상, 기본 테마 10개, DS 에뮬레이터 2종">
</p>
<p align="center"><sub>전원 버튼을 누른 뒤 메뉴까지 9.8초(0.4.2에서는 12.0초): QA 테스터가 스톱워치로 측정했으며 기종은 기록하지 않았습니다. BananaDS의 2배속 처리량은 RG DS Plus에서 9개 게임을 0.4.2와 비교한 평균입니다. 0.4.2에서 커널 시작부터 메뉴까지는 RG DS 3.9초, RG DS Plus 5.9초였습니다.</sub></p>

<a id="seen-on-youtube"></a>
<img src="docs/img/readme/h-videos.png" width="100%" alt="">

## 영상으로 보는 BananaOS

<table>
  <tr>
    <td align="center" width="33%">
      <a href="https://www.youtube.com/watch?v=yW6LavgyhL4&t=948s"><img src="docs/img/readme/video-yW6LavgyhL4.png" alt="Retro Game Corps의 Anbernic RG DS Plus 커스텀 펌웨어 소개 영상"></a><br>
      <sub><a href="https://www.youtube.com/@RetroGameCorps">Retro Game Corps</a>: Anbernic RG DS Plus용 커스텀 펌웨어 소개. BananaOS는 15:48부터.</sub>
    </td>
    <td align="center" width="33%">
      <a href="https://www.youtube.com/watch?v=KPENdDlkI5M"><img src="docs/img/readme/video-KPENdDlkI5M.png" alt="forthenext의 ANBERNIC RG DS Plus와 BananaOS 게임 테스트 영상"></a><br>
      <sub><a href="https://www.youtube.com/@forthenext">forthenext</a>: ANBERNIC RG DS Plus와 BananaOS 게임 테스트.</sub>
    </td>
    <td align="center" width="33%">
      <a href="https://www.youtube.com/watch?v=8eFy3ZvNbbg"><img src="docs/img/readme/video-8eFy3ZvNbbg.png" alt="Trenton Faykus의 RG DS Plus 펌웨어 4종 비교 영상"></a><br>
      <sub><a href="https://www.youtube.com/@trentonfaykus">Trenton Faykus</a>: RG DS Plus의 펌웨어 4종을 테스트하고 BananaOS를 고른 이유.</sub>
    </td>
  </tr>
</table>
<p align="center"><sub>모두 감사합니다! BananaOS 영상을 만들었다면 <a href="https://discord.gg/3wf73cK2Qq">Discord</a>에 알려 주세요.</sub></p>

<a id="new-in-0-5-3-6"></a>
<img src="docs/img/readme/h-new.png" width="100%" alt="">

## 0.5.3.6 변경 사항

전체 목록: [0.5.3.6 릴리스 노트](https://github.com/JorreFog/BananaLinux/releases/tag/v0.5.3.6). 베타 테스터가 먼저 사용한 0.5.3.5와 0.5.3.6 빌드를 합쳤습니다. Wi-Fi 업데이트 전용으로, 새 카드 이미지는 없습니다.

- **DS 게임에서 마이크 음성 개선:** BananaDS는 노이즈 게이트를 적용하기 전에 작은 마이크 신호를 키웁니다. 이제 닌텐독스가 이름을 알아듣고, 모노 녹음 프로그램에도 실제 마이크 채널이 들어갑니다.
- **RetroAchievements 목록:** 게임에서 X › 도전 과제, 또는 인게임 메뉴의 전체 도전 과제에서 배지와 달성한 항목을 볼 수 있습니다.
- **정수 배율:** 게임 해상도의 정수 배수로 확대해 픽셀을 선명하게 표시합니다(설정 › 기타 게임기 › 화면 및 소리). BananaFront는 시스템별 화면 크기도 기억합니다.
- **게임 도중 화면이 어두워지지 않음:** 메뉴가 게임 실행 중임을 감지해 화면을 어둡게 하거나 절전으로 전환하지 않습니다.
- **시스템 전반 점검 및 30건 이상 수정:** Banana 카드 두 장을 꽂은 경우, 업데이트 확인, 덮개와 절전, Save Mover의 GBA 세이브, 세이브를 포함한 게임 삭제, 손상된 ZIP과 ROM, Wi-Fi 재검색, Bshare, 활동 기록을 점검했습니다.
- **기타:** 메뉴 소리를 끄면 두 DS 에뮬레이터 메뉴 모두 무음이 됩니다. 3D 해상도를 1~4배 순으로 표시하고, 이름이 같은 게임은 파일명을 표시합니다. 기기별 머신 ID, Tailscale용 VPN 모듈(tun), 앱 스토어의 tonywei92 제작 **Banana Player**도 추가됐습니다.

<a id="new-in-0-5-3-4"></a>

## 0.5.3.4 변경 사항

전체 목록: [0.5.3.4 릴리스 노트](https://github.com/JorreFog/BananaLinux/releases/tag/v0.5.3.4). 베타 테스터가 먼저 사용한 0.5.3 계열 빌드를 합쳤습니다. Wi-Fi 업데이트 전용으로, 새 카드 이미지는 없습니다.

> [!IMPORTANT]
> **Poketool과 PortMaster는 이제 앱 스토어에서 설치합니다.** 기본 내장에서 제외됐지만, 포켓몬 보관함과 설치한 포트는 카드에 그대로 남습니다.

- **새 언어 3종:** 스페인어(Español, Pixelado Dev), 이탈리아어(Italiano, Olympicus), 핀란드어(Suomi, HANHITSI)가 추가됐습니다. 감사합니다! 설정 › 시스템 › 언어에서 선택할 수 있으며, 포켓몬 도우미는 스페인어판 게임도 인식합니다.
- **GBA 포켓몬 도우미:** 루비·사파이어·에메랄드·파이어레드·리프그린과 Glazed, Gaia, Heart & Soul, Lazarus, Seaglass, SoulGold, Unbound에서 DS 도우미의 전투, 파티, 팀, 현재 위치, 지도, 가이드, 도감, 여행 기록을 지원합니다. 너즐록 방식의 **챌린지 모드**도 있습니다(설정 › 기타 게임기 › 보조 화면).
- **스피커 EQ:** RG DS Plus 스피커 전용 프로필, 7개 슬라이더 또는 직접 만든 Equalizer APO 프로필을 사용할 수 있습니다(설정 › 화면 및 소리). 스피커에만 적용됩니다.
- **Game & Watch:** MAME으로 두 화면을 지원합니다. **Commodore 64**와 **ZX Spectrum**도 기본 지원합니다.
- **활동 기록:** 홈에서 플레이 시간, 타임라인과 추이, 다음에 플레이할 게임을 확인할 수 있습니다.
- **읽기 쉬운 설정:** 한 줄씩 간단히 설명하고, 각 선택지 아래에 어떤 기능인지 표시합니다.
- **BananaDS:** 검은 동굴과 뿌옇게 보이던 안개(블랙 2 전기돌동굴)를 수정했습니다. 게임별 **DS CPU 속도**는 최대 2133 MHz이며, 빨리감기를 끝낼 때 나던 잡음도 없앴습니다.
- **안전한 저장과 업데이트:** RetroArch와 BananaFront 세이브를 한 폴더로 모았습니다(`/data/saves`, 이전 복사본은 `banana/saves-legacy`). 카드가 가득 차도 세이브가 중간에 잘리지 않고, 업데이트가 끊겨도 기기가 부팅 불능이 되지 않습니다. 절전, 덮개, 블루투스도 수정했습니다.
- **앱 스토어:** kyannon의 듀얼 화면 GBA 앱 GBA DS를 추가했습니다.

<a id="new-in-0-5-2-2"></a>

## 0.5.2.2 변경 사항

전체 목록: [0.5.2.2 릴리스 노트](https://github.com/JorreFog/BananaLinux/releases/tag/v0.5.2.2). 비공개 베타에서 먼저 배포한 0.5.1과 0.5.2를 합쳤습니다. Wi-Fi 업데이트 전용으로, 새 카드 이미지는 없습니다.

> [!IMPORTANT]
> **종료와 재시작 메뉴가 이동했습니다.** 설정 › 시스템에는 더 이상 없습니다. 홈에서 **START**를 누른 뒤 **Y**를 눌러 **전원** 메뉴를 열면 절전, 재시작, 종료(A 두 번)를 선택할 수 있습니다. 어디서든 전원 버튼을 2초간 누르면 종료됩니다.

- **BananaOS 전용 플레이어 BananaFront:** 게임보이, 게임보이 컬러, GBA, 메가 드라이브, NES, SNES, PICO-8을 RetroArch 대신 BananaFront로 실행합니다. RG DS 기준 CPU 사용량은 게임보이 컬러 50%, GBA 40%, 메가 드라이브 33% 감소했습니다. 세이브, 상태 저장, 단축키는 그대로이며 설정 › 기타 게임기 › 프런트엔드에서 RetroArch로 바꿀 수 있습니다.
- **새 코어:** [BananaNES](https://github.com/JorreFog/BananaNES)(약 2배 빠르며 NES 기본값), [BananaGBA](https://github.com/JorreFog/BananaGBA), [BananaSNES](https://github.com/JorreFog/BananaSNES).
- **DS 포켓몬 도우미(알파):** 다이아몬드부터 화이트 2까지 DS 본가 9종 지원. 하단 터치 화면의 아이콘으로 포획 확률과 개체값을 보여주는 전투 도우미, 파티, 팀 점수, 현재 지역의 야생 포켓몬, 가이드, 게임 스프라이트를 쓰는 도감, 여행 기록을 엽니다. BananaDS 전용이며 기본은 꺼짐입니다(설정 › Nintendo DS › BananaDS › NDS 포켓몬 도우미).
- **러시아어(Русский):** Vladislav (LVD)와 Ruslan (Nestrahoff)이 번역했습니다. 감사합니다!
- **버튼 설정:** L2, R2, L3, R3에 기능을 지정할 수 있습니다. 새 DS 기본값은 L2 화면 전환, F + R 저장, F + L 불러오기입니다.
- **정리된 설정:** 에뮬레이터마다 전용 페이지를 마련하고 시스템 › 업데이트, 네트워크 › 블루투스처럼 하위 페이지로 구분했습니다.
- **BananaDS:** 3배·4배 성능이 좋아졌고, 게임별 타이밍에 ‘빠름, DSi CPU’를 추가했습니다(Pokémon HeartGold: Origin에서 60 fps).
- **파일과 공유:** NAS나 PC에서 SMB, SFTP, FTP로 게임을 가져오고 기기에서 압축을 풀 수 있습니다. 앱 스토어에 LocalSend용 Bshare도 있습니다.

<a id="new-in-0-5-0"></a>

## 0.5.0 변경 사항

모든 수정 사항은 [0.5.0 릴리스 노트](https://github.com/JorreFog/BananaLinux/releases/tag/v0.5.0)를 참고하세요.

**Nintendo DS**

- **BananaDS 12.6% 빨라지고 온도는 5 °C 낮아짐:** 정상 속도로 돌릴 때 CPU가 약 25% 적게 필요합니다(HeartGold: Origin, 코어 사용량 약 126% → 약 94%). 게임별 측정값: [docs/PERFORMANCE-0.5.0.md](docs/PERFORMANCE-0.5.0.md).
- **3배·4배 해상도(실험적):** BananaDS에서 설정 › Nintendo DS › 해상도 또는 게임별 설정으로 지정합니다. 4배는 RG DS Plus의 패널 해상도이며, Mario Kart DS 데모에서 55~59 fps입니다. 무거운 3D 게임에서는 4배로 실행하면 기기가 뜨거워져, 기본값은 2배로 유지합니다.
- **저지연 모드 개선(실험적):** BananaDS에서 버튼 입력이 약 두 번의 화면 갱신만큼 빨리 표시됩니다(프레임 시작부터 화면까지 48~60 ms → 17~23 ms). 음이 낮아지는 문제가 사라졌고 건너뛰는 프레임도 크게 줄었습니다. RG DS에서 SuperDrastic 저지연 모드의 끊김도 개선했습니다.
- **F + SELECT로 두 화면 전환:** 터치 위치도 따라가고 게임별로 기억합니다. **저장 슬롯**에 두 화면의 미리보기가 나오며, 새 **일시 정지 메뉴**에는 미리보기로 저장·불러오기, 빠른 설정, 단축키, 재시작이 있습니다.
- **홈의 DS 카트리지:** 표지나 게임 아이콘으로 표시합니다. 배터리 구동 중 장시간 절전하면 **절전 후 전원 끄기**가 자동으로 게임을 저장하고 종료합니다. 전원을 다시 켜면 게임으로 돌아갑니다.

**블루투스**

- **블루투스 헤드폰과 스피커:** aptX, aptX HD, LDAC, FastStream을 지원합니다(저지연 또는 최고 음질). 메뉴와 에뮬레이터에서 **블루투스 컨트롤러**를 쓸 수 있으며, 블루투스 재생 중에도 Wi-Fi가 작동합니다.

**업데이트와 게임 목록**

- **Wi-Fi 업데이트:** 설정 › 시스템 › 업데이트에서 기기로 확인, 다운로드, 검증합니다.
- **홈 서버 동기화:** BananaOS의 **Romhost** 또는 **RomM**으로 게임, 표지, 세이브를 로컬 네트워크 서버와 동기화합니다. 충돌하면 세이브를 둘 다 보존합니다.
- **게임 삭제:** 게임 페이지에서 삭제해도 세이브는 카드에 남습니다.

**하단 화면의 게임 도우미**

- **포켓몬 도우미:** Lidor Itzhari의 [PokeDaisy](https://github.com/lidor30/pokedaisy)에서 영감을 받아 하단 화면 전체에 맞게 재설계했습니다. 파티, 요약, 타입과 기술 상성을 표시하는 전투 화면, 지도, 가방, 도감, 가이드를 제공합니다. 루비·사파이어·에메랄드·파이어레드·리프그린과 Pokémon Unbound를 지원합니다.
- **GBA 게임 도우미**(기본 꺼짐): 500개 이상 게임의 상태, 아이템, 보스, 지도, 진행 상황을 표시합니다. 아직 검증하지 않은 게임도 있으니 잘못된 숫자가 있으면 알려 주세요.

**화면과 조작**

- **기본 레이아웃 테마 10종:** 테마 파일로 메뉴 전체를 꾸밀 수 있습니다. Banana Theme Studio로 만든 [기본 테마 10종](#themes)을 설정 › 화면 및 소리 › 테마에서 고를 수 있습니다. RG DS에서 모양은 그대로 유지하면서 테마 엔진은 2~4배 빨라졌습니다.
- **새로운 첫 부팅:** 시작 애니메이션 뒤에 언어, Wi-Fi와 연결 테스트, 시간대, DS 이름, RetroAchievements, 표지 설정을 단계별로 안내합니다. 설정 › 시스템 › 초기 설정에서 다시 열 수 있습니다.
- **제작진과 UX 개선:** 제작진은 설정 › 시스템 › 제작진에서 확인할 수 있습니다. 재시작 후 밝기 유지, 고정 프레임에 표지 표시, 강조색, L/R 페이지 이동, 스틱 탐색, 전원 메뉴, 표시할 게임기, 단축키 페이지를 추가하거나 개선했습니다.

**기타 게임기와 성능**

- **N64 성능 개선:** N64 기본 해상도에서 RG DS Plus의 Banjo-Kazooie(속도 제한 해제)는 64 → 126 fps, RG DS의 Bomberman 64는 70% → 99% 속도로 개선됐습니다. **PlayStation:** RG DS Plus의 Silent Hill에서 30초당 지연 프레임 20~41개와 소리 끊김 3~6회가 모두 0이 됐습니다. RetroAchievements를 쓰는 **GBA** 게임은 실행 시간이 최대 26초에서 약 0.25초로 줄었습니다. 시스템별 에뮬레이터 선택과 화면 테두리도 추가했습니다.
- **부팅** 시간은 전원 버튼에서 메뉴까지 12.0초 → 9.8초(QA 스톱워치, 기종 미기록). 얕은 절전 상태에서 벗어나지 못하던 문제를 고쳐 **깊은 절전**이 다시 작동합니다.
- **중국어 간체(简体中文):** Majirefy의 0.5.0 번역에서 610줄을 추가하고 344줄을 수정했습니다. 감사합니다! RetroArch 메뉴와 메시지도 언어 설정을 따릅니다.

<a id="get-it"></a>
<img src="docs/img/readme/h-install.png" width="100%" alt="">

## 설치 및 업데이트

### 새로 설치하기

<p align="center">
  <a href="https://github.com/jesussaves-ai/banana-linux-flasher"><img src="docs/img/readme/flasher.png" width="100%" alt="BananaLinux Flasher: 기기와 microSD 카드를 고르고 다운로드 후 기록합니다. SHA-256 검증. Windows, Linux, macOS용."></a>
</p>

이미지를 구우면 선택한 카드의 내용이 지워집니다. 필요한 자료를 먼저 백업하고 올바른 드라이브를 선택했는지 확인하세요.

원본판은 jesussaves-ai의 [BananaLinux Flasher](https://github.com/jesussaves-ai/banana-linux-flasher)로 설치할 수 있습니다. 기기와 microSD 카드를 고른 뒤 다운로드하고 굽습니다. 이 도구는 최신 원본 BananaOS 이미지의 SHA-256을 확인하고 PC 자체 디스크에는 쓰지 않습니다.

- Windows: [Flasher 릴리스](https://github.com/jesussaves-ai/banana-linux-flasher/releases/latest)에서 `BananaLinuxFlasher.exe`를 받아 관리자 권한으로 실행합니다. 서명되지 않은 커뮤니티 빌드로 SmartScreen에서 ‘추가 정보 › 실행’을 표시할 수 있습니다.
- Linux 및 macOS: 소스에서 Python 3와 Tkinter로 실행합니다(`python3 flash_banana.py`).

수동으로 구우려면 [원본 0.5.0 릴리스](https://github.com/JorreFog/BananaLinux/releases/tag/v0.5.0)에서 기종에 맞는 이미지를 받아 압축을 풀지 않고 [Raspberry Pi Imager](https://www.raspberrypi.com/software/)에서 엽니다(OS 선택 › 사용자 지정 이미지 사용). balenaEtcher로 기록한 카드가 부팅되지 않았다는 제보가 여러 건 있어 원본에서는 권장하지 않습니다.

| 기기 | 이미지 | 업데이트 패키지 |
|---|---|---|
| RG DS Plus | [banana-rgds-plus.img.gz](https://github.com/JorreFog/BananaLinux/releases/download/v0.5.0/banana-rgds-plus.img.gz) | [banana-rgds-plus-0.5.0.update.tar](https://github.com/JorreFog/BananaLinux/releases/download/v0.5.0/banana-rgds-plus-0.5.0.update.tar) |
| RG DS | [banana-rgds.img.gz](https://github.com/JorreFog/BananaLinux/releases/download/v0.5.0/banana-rgds.img.gz) | [banana-rgds-0.5.0.update.tar](https://github.com/JorreFog/BananaLinux/releases/download/v0.5.0/banana-rgds-0.5.0.update.tar) |

카드를 넣고 전원을 켭니다. 처음 부팅할 때 데이터 파티션을 준비하고 시작 애니메이션을 재생한 뒤 언어, Wi-Fi와 연결 테스트, 시간대, DS 이름, RetroAchievements 계정, 표지 설정을 안내합니다. B로 각 단계를 건너뛰거나 START로 설정 전체를 건너뛸 수 있습니다. 게임을 추가하려면 PC에서 `BANANA` 드라이브를 열고 `roms/nds`, `roms/gba` 등 기종별 폴더에 복사하거나 Wi-Fi로 전송하세요. 폴더 목록은 카드의 `banana/README.txt`에 있습니다.

<a id="update"></a>
### 기존 설치 업데이트

- **0.4.x에서:** RG DS Plus는 `banana-rgds-plus-0.5.0.update.tar`, RG DS는 `banana-rgds-0.5.0.update.tar`를 카드의 `banana/updates`에 넣습니다. 설정 › 시스템 › 업데이트에서 패키지를 선택하고 A를 두 번 누르세요. 카드의 다른 시스템 슬롯에 설치되고, 다음 재시작부터 적용됩니다. 설정 › 시스템 › 이전 버전에서 직전 버전으로 돌아갈 수 있습니다. 게임과 세이브, 설정은 유지됩니다.
- **0.5.0 베타에서:** 설정 › 시스템 › 업데이트에서 Wi-Fi로 0.5.0을 찾습니다. 앞으로 정식 릴리스만 받으려면 같은 화면에서 베타 채널을 끄세요.
- **0.5.0부터 Wi-Fi 업데이트:** 설정 › 시스템 › 업데이트(0.5.2.2부터는 원문 메뉴명이 Updates)에서 릴리스를 확인하고 기종에 맞는 패키지를 다운로드한 뒤 검증합니다. 원본 0.5.0 이상에서는 0.5.3.6을 찾습니다. 파일이 손상됐다는 메시지가 나오면 다시 받고 릴리스의 `SHA256SUMS-<handheld>.txt`와 SHA-256을 비교하세요.

업데이트 후 처음 시작할 때 카드의 기존 정보를 채운 상태로 새 초기 설정이 한 번 실행됩니다.

### 세이브 옮기기

GammaOS나 ROCKNIX에서 옮기나요? [Save Mover](https://jorrefog.github.io/BananaLinux/save-mover/)로 브라우저에서 세이브를 백업하고 변환해 카드의 폴더에 배치할 수 있습니다. 게임 파일 옆에 ROCKNIX의 `.dsv` 파일을 두면 처음 실행할 때 해당 세이브를 사용합니다.

<a id="a-tour"></a>
<img src="docs/img/readme/h-tour.png" width="100%" alt="">

## 화면 둘러보기

RG DS Plus에서 원본 0.4.2를 실행해 촬영한 화면입니다. 0.5.0의 레이아웃은 [테마](#themes)를 참고하세요.

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/img/readme/shot-home.png" alt="Nintendo DS가 선택된 홈. 상단 화면에 최근 게임과 플레이 통계"><br><sub>홈: 게임기, 최근 게임, 플레이 통계.</sub></td>
    <td align="center" width="33%"><img src="docs/img/readme/shot-library.png" alt="DS 게임 목록. 위에 포켓몬스터 블랙 2의 표지와 장르, 연도, 플레이 횟수, 시간과 도전 과제. 아래에 카트리지 목록"><br><sub>게임 목록: 표지, 플레이 시간, 도전 과제 진행 상황.</sub></td>
    <td align="center" width="33%"><img src="docs/img/readme/shot-options.png" alt="게임별 에뮬레이터, 셰이더, 멀티스레드 3D, 마이크와 이름 설정"><br><sub>게임별 옵션: 에뮬레이터와 설정을 게임마다 지정.</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/img/readme/shot-game.png" alt="두 패널에 표시된 Mario Kart DS 타이틀 화면"><br><sub>게임 실행: 패널마다 DS 화면 하나.</sub></td>
    <td align="center"><img src="docs/img/readme/shot-game-menu.png" alt="위에 세션과 저장 기록, 아래에 계속하기, 저장, 불러오기, 빠른 설정, 재시작, 종료"><br><sub>인게임 메뉴: 저장, 불러오기, 빠른 설정.</sub></td>
    <td align="center"><img src="docs/img/readme/shot-store.png" alt="앱 스토어의 eReaderDS 업데이트와 앱 목록"><br><sub>앱 스토어: 메뉴에서 앱을 설치하고 업데이트.</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/img/readme/shot-settings.png" alt="설정의 6개 카테고리와 선택한 항목 설명"><br><sub>설정: 카테고리 6개와 상단 설명.</sub></td>
    <td align="center"><img src="docs/img/readme/shot-light.png" alt="따뜻한 종이색으로 표시한 밝은 테마"><br><sub>밝은 테마: 같은 화면을 밝은 색으로.</sub></td>
    <td align="center"><img src="docs/img/readme/shot-carts.png" alt="Mario Kart DS가 선택된 3D 카트리지 선반"><br><sub>카트리지 테마: 3D 선반에서 게임 탐색(실험적).</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/img/readme/shot-zh-home.png" alt="중국어 간체 홈 화면"><br><sub>중국어 간체: Majirefy 번역.</sub></td>
    <td align="center"><img src="docs/img/readme/shot-zh-settings.png" alt="중국어 간체로 표시한 설정 카테고리"><br><sub>중국어 간체 설정 화면.</sub></td>
    <td align="center"><img src="docs/img/readme/shot-nds.png" alt="Nintendo DS 설정: BananaDS, 빠른 재개, 언어, 이름, 2배 LCD 격자 셰이더"><br><sub>Nintendo DS 설정: 에뮬레이터, 셰이더, DS 언어와 이름.</sub></td>
  </tr>
</table>

<p align="center">
  <img src="docs/img/boot-animation.gif" width="300" alt="위에는 픽셀 아트 바나나 송이, 아래에는 콘솔에 들어가는 BANANA 카트리지">
</p>
<p align="center"><sub>부팅 애니메이션.</sub></p>

<a id="nintendo-ds"></a>
<img src="docs/img/readme/h-emulators.png" width="100%" alt="">

## Nintendo DS: 원본 에뮬레이터 2종

<p align="center">
  <img src="docs/img/readme/emulators.png" width="100%" alt="SuperDrastic: 2배 Gengis Engine 3D, 게임별 CPU, 저장 미리보기와 셰이더. BananaDS: RetroAchievements, Nintendo WFC, 실제 마이크, 치트, 빨리감기.">
</p>

두 에뮬레이터 모두 DS의 각 화면을 별도 패널에 표시하며 인게임 메뉴에서 상태 저장, 셰이더, 빠른 설정을 지원합니다. 설정 › Nintendo DS에서 기본값을 지정하거나 게임 목록의 X 메뉴에서 게임별로 선택하세요.

| | [SuperDrastic](https://github.com/JorreFog/SuperDrastic) | BananaDS |
|---|---|---|
| 코어 | Exophase의 DraStic을 RG DS와 RG DS Plus에 맞게 수정 | BananaOS 화면 출력과 메뉴를 사용하는 melonDS 코어 |
| 3D | Gengis Engine 2배, 멀티스레드 | Gengis Engine 2배, 멀티스레드. 3배·4배는 실험적 |
| 저지연(실험적) | 지원 | 지원. 버튼 입력이 화면 갱신 약 두 번만큼 빨리 표시됨 |
| CPU 클럭 | 게임별 조정 | 부하가 높은 프레임도 제시간에 처리할 수 있을 때만 클럭을 낮춤 |
| RetroAchievements | 미지원 | 초기 설정의 계정으로 소프트코어 지원 |
| 온라인 플레이 | 미지원 | Kaeru를 통한 Nintendo WFC |
| 마이크 | 바람 불기 버튼 | 실제 마이크 |
| 기타 | 셰이더, 두 화면 미리보기가 있는 저장 슬롯 | 4,000개 이상 게임의 치트, 빨리감기(R2), FPS 표시, 스크린샷(F + L2), 두 화면 미리보기가 있는 저장 슬롯 |

F 또는 Anbernic 버튼으로 인게임 메뉴를 엽니다. 두 에뮬레이터에서 F + R은 상태 저장, F + L은 불러오기, L2(또는 F + SELECT)는 화면 전환, R2는 빨리감기, L3는 마이크에 바람 불기입니다. 설정 › Nintendo DS › 버튼에서 L2, R2, L3, R3를 변경할 수 있습니다. 메뉴와 에뮬레이터의 연동 규약은 [docs/EMULATORS.md](docs/EMULATORS.md)를 참고하세요.

<a id="and-the-rest"></a>
<img src="docs/img/readme/h-systems.png" width="100%" alt="">

## 기타 게임기, 앱과 포트

- **기타 게임기:** 게임보이, 게임보이 컬러, GBA, 메가 드라이브, NES, SNES, PICO-8은 BananaOS의 자체 플레이어 BananaFront에서 실행됩니다. Commodore 64와 ZX Spectrum 역시 BananaFront를 사용하며, 하단 터치 키보드(또는 게임 중 F + B)를 지원합니다. PlayStation과 N64는 RetroArch에서 실행합니다. 게임은 한 화면에, 저장·불러오기·메뉴·빨리감기·종료 터치 버튼이나 도우미는 다른 화면에 표시됩니다. 설정 › 기타 게임기에서 셰이더, 화면 테두리와 에뮬레이터를 지정합니다. 2D 게임기에서는 R2가 빨리감기이며, 버튼 설정에서 L2, R2, L3, R3의 역할을 바꿀 수 있습니다.
- **하단 화면 도우미:** 루비·사파이어·에메랄드·파이어레드·리프그린과 Glazed, Gaia, Heart & Soul, Lazarus, Seaglass, SoulGold, Unbound용 포켓몬 도우미(너즐록 방식 챌린지 모드 포함), GBA 게임 500개 이상의 도우미(기본 꺼짐), BananaDS의 DS 포켓몬 도우미 알파(다이아몬드, 펄, 플래티넘, 하트골드, 소울실버, 블랙, 화이트, 블랙 2, 화이트 2, 기본 꺼짐)를 제공합니다. 자세한 내용은 [docs/COMPANIONS.md](docs/COMPANIONS.md)를 참고하세요.
- **Game & Watch 듀얼 화면:** MAME ROM과 아트워크 ZIP을 풀지 않고 각각 `roms/gameandwatch`, `roms/gameandwatch/artwork`에 넣습니다. 멀티스크린 게임은 패널마다 한 화면을 표시하고 LCD 주변에 기기 아트워크를 그립니다. 이름은 자동으로 채워지고 표지는 아트워크에서 만듭니다. F는 MAME 메뉴, L2는 화면 전환, F + L2는 스크린샷입니다.
- **포트와 PICO-8:** 앱 스토어의 PortMaster와 ROCKNIX에서처럼 포트 게임을 사용할 수 있습니다. PICO-8은 fake-08을 사용하거나, 카드에 있는 공식 PICO-8로 실행합니다.
- **앱 스토어:** 메뉴에서 Döda Kvarter, Poketool(포켓몬 보관함 및 세이브 편집기), PortMaster, GBA DS(kyannon의 듀얼 화면 GBA), Bshare(LocalSend), eReaderDS를 설치하고 업데이트할 수 있습니다.
- **활동 기록:** 홈에서 플레이 시간, 타임라인, 추이, 다음에 플레이할 게임을 볼 수 있습니다.
- **검색과 표지:** SELECT를 눌러 모든 게임기의 게임을 이름, 장르, 연도로 검색합니다. 최근 플레이와 즐겨찾기 목록, libretro 또는 [TwilightBoxart](https://boxart.kirovair.com/) 표지, RG DS Plus의 두 번째 SD 카드에 있는 게임을 지원합니다.
- **홈 서버의 게임 목록:** BananaOS의 Romhost나 RomM으로 게임, 표지, 세이브를 동기화합니다(설정 › 네트워크 › 홈 서버).
- **파일:** 홈에서 카드 및 RG DS Plus의 두 번째 SD 카드에 있는 파일과 폴더를 복사, 이동, 이름 변경, 삭제하고 폴더를 만들 수 있습니다. 복사하는 동안 화면이 유지되며 Y를 두 번 누르면 중지됩니다. SMB, SFTP, FTP(S)로 NAS나 PC의 게임을 유형에 맞는 폴더에 받거나, 어느 카드든 선택하거나 만든 폴더로 내려받고 원하는 위치에 붙여넣을 수 있습니다. 프로토콜과 관계없이 중단된 다운로드를 이어받으며, 다중 분할 및 암호가 있는 ZIP·7z·RAR도 풉니다. 이미 카드에 있는 압축 파일도 지원합니다. 덮개를 닫으면 다운로드가 끝난 뒤 절전합니다.
- **파일 공유:** Wi-Fi에서 `\\<address>\banana`에 접속합니다(아이디 `banana`, 비밀번호 `linux`). 복사한 게임은 메뉴에 표시됩니다.

| 게임기 | 코어(첫 번째가 기본값. RK3566 Cortex-A55용 RetroArch 1.22 코어) |
|---|---|
| GBA | gpSP, mGBA 또는 BananaGBA |
| 게임보이, 게임보이 컬러 | Gambatte |
| NES | BananaNES(FCEUmm 포크) 또는 FCEUmm |
| SNES | Snes9x 또는 BananaSNES |
| Mega Drive | PicoDrive |
| PICO-8 | fake-08 |
| Commodore 64 | VICE |
| ZX Spectrum | Fuse |
| PlayStation | PCSX ReARMed |
| N64 | Mupen64Plus-Next |

<a id="themes"></a>
<img src="docs/img/readme/h-themes.png" width="100%" alt="">

## 테마

0.5.0부터 테마 파일이 메뉴 전체의 배치, 모양, 동작을 정합니다. 레이아웃 테마 10개가 기본 제공되며, **설정 › 화면 및 소리 › 테마**에서 A를 눌러 미리보기 갤러리를 엽니다. 테마는 브라우저에서 실행되는 **Banana Theme Studio**로 만들었습니다.

<p align="center">
  <img src="docs/img/readme/themes.png" width="100%" alt="홈 화면 테마 10종: Comic Panel, Coral Reef, Felt Table, Neon Arcade, Oak Bookshelf, Orbital HUD, Paper Notebook, Phosphor Terminal, Swiss Poster, Vinyl Lounge">
</p>
<p align="center"><sub>Banana Theme Studio에서 본 각 테마의 상·하단 홈 화면.</sub></p>

- 직접 만들거나 기존 테마를 편집하려면 [Banana Theme Studio](https://jorrefog.github.io/BananaLinux/theme-studio/)를 여세요. 설치할 필요가 없고, 작업 내용은 PC 밖으로 전송되지 않습니다.
- 카드의 `banana/themes/`에 테마를 넣은 뒤 설정에서 선택하세요(파일 공유를 이용하거나 카드를 PC에 꽂으세요). 기본 테마와 이름이 같으면 해당 테마를 대신 사용합니다. **어두운 테마(Dark)**를 고르면 기본 모양으로 돌아갑니다.
- 제작 안내: [docs/MAKE-A-THEME.md](docs/MAKE-A-THEME.md). 파일 형식: [docs/THEMES.md](docs/THEMES.md).

<a id="made-for-it"></a>
<img src="docs/img/readme/h-hardware.png" width="100%" alt="">

## 두 화면과 덮개에 맞춘 설계

- **절전과 재개:** 덮개를 닫으면 게임을 멈추고 카드에 쓰기를 마친 뒤 절전합니다. 열면 게임이 이어집니다. 가방 안에서 깨어나도 다시 절전합니다. 배터리로 오래 절전할 때 **절전 후 전원 끄기**가 게임을 저장하고 종료하며, 다시 켜면 게임으로 돌아갑니다.
- **별도 설정 없는 오디오:** 게임 중에도 헤드폰을 꽂는 즉시 스피커와 헤드폰 출력이 전환됩니다. 블루투스 헤드폰·스피커는 aptX, aptX HD, LDAC, FastStream을 지원합니다. 설정 › 화면 및 소리의 스피커 EQ에는 RG DS Plus 스피커 전용 프로필이 있습니다.
- **배터리 관리:** 절전 중에도 배터리를 확인하고 완전히 방전되기 전에 안전하게 종료합니다. LED는 ROCKNIX처럼 녹색, 20%에서 빨간색, 5%에서 빨간색 깜박임, 충전 중 주황색으로 표시됩니다.

<details>
<summary>하드웨어 세부 정보</summary>

- RG DS의 640×480 또는 RG DS Plus의 1024×768 화면 두 개를 컴포지터 없이 직접 구동합니다.
- RG DS는 디바이스 트리에서 화면 주사율을 60.10 Hz에서 60.0013 Hz로 조정합니다. RG DS Plus는 첫 부팅 시 `banana-panel-tune`이 실제 픽셀 클럭을 읽어 두 화면을 59.999 Hz로 맞춥니다.
- 사운드 서버 없이 RG DS Plus의 AW88166 앰프 또는 헤드폰으로 바로 출력합니다. 마이크는 rk817에서 최대 레벨로 녹음합니다.

</details>

<a id="status"></a>
<img src="docs/img/readme/h-status.png" width="100%" alt="">

## 개발 상태 및 알려진 문제

원본 BananaOS는 베타입니다. QA 팀이 36개 항목으로 두 기종에서 0.5.0-beta.1부터 beta.12까지 테스트했습니다. 확인된 제보는 수정했거나 아래에 적었습니다. 두 기종의 업데이트 패키지를 이전 빌드 위에 설치했고, 베타 채널 Wi-Fi 업데이트도 확인했습니다. 성능은 모두 기기 자체 화면에서 측정했습니다. 0.5.2.2는 두 기종에서 DS 도우미를 게임별로 확인했습니다. 0.5.3.4는 두 기종에 업데이트로 설치해 두 DS 에뮬레이터와 BananaFront를 테스트했습니다. 0.5.3.6도 두 기종에 업데이트하고 BananaDS, SuperDrastic, BananaFront에 부하 테스트 ROM을 실행했습니다. 해당 원본 릴리스에 대한 검증이며 호환성을 보장하지는 않습니다.

0.5.3.6의 알려진 문제:

- **번역:** 0.5.3.5와 0.5.3.6에 추가한 도전 과제 목록과 정수 배율 문구는 다음 번역 반영 전까지 다른 언어에서도 영어로 표시됩니다.
- **DS 마이크 수정**은 사람 목소리 크기로 녹음한 신호를 사용해 점검했습니다. 실제 음성으로 사용한 결과를 알려 주세요. SuperDrastic은 여전히 바람 불기 버튼만 지원합니다.
- **정수 배율**은 화면 테두리를 켜면 RetroArch 게임기에 적용되지 않습니다.

0.5.3.4부터 알려진 문제:

- **번역:** 0.5.3.4에 추가된 설정 설명, 스피커 EQ, 활동 기록은 번역 반영 전까지 영어로 보입니다.
- **스피커 EQ:** 전용 프로필은 RG DS Plus용입니다. RG DS는 슬라이더만 제공합니다.
- **활동 기록**은 해당 페이지를 처음 연 시점부터 기록됩니다.
- **포켓몬스터 화이트 2**는 BananaDS에서 전투 중 포켓몬을 교체하면 멈출 수 있습니다([#169](https://github.com/JorreFog/BananaLinux/pull/169)). SuperDrastic은 영향을 받지 않습니다. HeartGold: Origin의 도우미는 전투 페이지가 비어 있습니다.

0.5.2.2부터 알려진 문제:

- **DS 포켓몬 도우미는 알파 버전입니다.** BananaDS 전용으로, SuperDrastic을 지정한 게임에는 아이콘이 표시되지 않습니다. 블랙 2와 화이트 2의 계절을 아직 게임에서 읽지 못하므로 현재 위치 페이지에서 선택하세요. 시작할 때 터치가 필요한 게임은 도우미를 켠 채 모두 테스트하지는 않았습니다.
- **번역:** 중국어와 러시아어 번역 이후 추가된 DS 도우미와 재편된 설정은 영어 또는 기계 번역 초안으로 표시됩니다. 러시아어 홈의 START 표시와 설정의 전원 버튼 표시도 조금 깁니다.

0.5.0부터 알려진 문제:

- **DSi 게임과 DSiWare**(.dsi, .cia. .7z는 먼저 압축 해제)는 본인 DSi에서 추출한 BIOS가 있어야 BananaDS에서 실행됩니다. `dsi_bios9.bin`과 `dsi_bios7.bin`(각 64 KB)을 카드의 `bios/`에 넣으세요. `DSI_bios9.bin`처럼 대문자로 시작하는 이름이나 그 안의 `DSi BIOS` 폴더도 인식합니다. 본인 DSi의 NAND(`dsi_nand.bin`, 선택)도 같은 곳에 넣을 수 있습니다. 없으면 BananaDS가 자체 NAND에 DSiWare 세이브를 저장합니다. BIOS가 없으면 흰 화면에서 멈춥니다. 포켓몬스터 블랙 2·화이트 2 등 DSi 대응 DS 게임은 DS 모드로 실행됩니다.
- **RG DS Plus의 SuperDrastic 저지연 모드**는 끈 상태보다 약간 덜 부드럽습니다. BananaDS 저지연 모드는 두 기종에서 부드럽게 작동합니다.
- **무거운 테마**(Neon Arcade, Vinyl Lounge, Oak Bookshelf)는 홈 목록을 움직일 때 프레임이 떨어질 수 있습니다.
- **중국어:** Majirefy의 0.5.0 번역 이후 추가된 초기 설정 슬라이드, 저지연 도움말, 일부 제작진 문구는 다음 반영 전까지 영어 또는 초안으로 표시됩니다.
- **RetroAchievements**가 인식하지 못한 게임에서 ‘Achievement Unlocked: Unsupported Game Version’을 표시하지만, 실제 달성 처리되지는 않습니다.
- **4배 해상도**는 무거운 3D 게임에서 발열이 커집니다. 오래 플레이할 때는 2배를 사용하세요.
- **장시간 절전 뒤 DS 게임이 멈출 수 있습니다.** 덮개를 2시간 닫아 둔 사례가 제보됐습니다. 인게임 메뉴와 종료는 작동합니다. 원인을 조사 중입니다.
- **전원이 꺼진 상태에서 충전:** 충전은 되지만 OS가 제어하는 LED는 점등되지 않습니다. 이후 표시되는 배터리 잔량이 낮거나 충전이 끝날 때까지 95% 근처에서 멈춰 보일 수 있습니다([#99](https://github.com/JorreFog/BananaLinux/issues/99), [#104](https://github.com/JorreFog/BananaLinux/issues/104), [#116](https://github.com/JorreFog/BananaLinux/issues/116)).
- **블루투스 헤드폰**은 SteelSeries 헤드셋으로 테스트했습니다(이전 베타에서는 AirPods도 사용). 다른 제품에서 어떻게 작동하는지 알려 주세요.

아직 지원하지 않는 기능:

- 두 기종 공용 카드 이미지. 현재는 기종별 이미지가 따로 있습니다.

향후 계획: [docs/ROADMAP.md](docs/ROADMAP.md). 원본 버전별 변경 내역: [릴리스](https://github.com/JorreFog/BananaLinux/releases).

<a id="build"></a>
<img src="docs/img/readme/h-build.png" width="100%" alt="">

## 빌드

### 소스에서 빌드

Linux에서 빌드합니다(Debian/Ubuntu 패키지: `build-essential bc bison flex libssl-dev libelf-dev unzip rsync cpio python3-dev swig libgnutls28-dev`). 이 원본 문서가 대상으로 하는 태그는 `v0.5.3.6`입니다.

```sh
make rgds          # output/rgds/images/banana-rgds.img.gz
make rgds-plus     # output/rgds-plus/images/banana-rgds-plus.img.gz
```

첫 빌드에서는 Buildroot와 전체 빌드 의존성을 내려받으며, 한 시간 이상 걸립니다. 휴대기가 없어도 QEMU에서 이미지 전체를 부팅할 수 있습니다(`tools/qemu-boot.sh`, CI의 `boot` 작업). 첫 부팅, 가상 패널 2개의 메뉴, 라이브러리에서 게임 실행, 설정에서 종료를 확인합니다.

### 메뉴 개발

실제 기기가 없어도 됩니다.

```sh
make ui            # 이 컴퓨터용 ui/banana-ui
make test          # 테스트용 게임 목록으로 메뉴를 ui/tests/out에 렌더링
```

| 경로 | 내용 |
|---|---|
| `ui/` | `banana-ui`: KMS 호스트(`src/`), ROCKNIXDS Pixel 엔진(`rnds/`), 리소스, 화면 없는 테스트 |
| `system/bananad/` | `bananad`(절전, 덮개, 전원 버튼, LED, 오디오 경로, 볼륨·밝기, 배터리 보호)와 `banana-panel-tune` |
| `system/rootfs/` | init, 첫 부팅, `banana-perf`, 절전 훅, 게임 런처, 기본 설정 |
| `buildroot/` | 기본 빌드 설정, Banana 패키지, RG DS 보드(커널 패치, 디바이스 트리, 드라이버, U-Boot, 이미지 배치) |
| `store/` | 앱 스토어 목록 |
| `tools/` | 메뉴 엔진 가져오기, ROCKNIX 하드웨어 동기화, 픽셀 바나나 송이, 로고, 부팅 애니메이션, Banana Theme Studio(`theme-studio/`), README 그림(`make-readme-art.py`) |
| `web/` | GitHub Pages 웹사이트: [Save Mover](https://jorrefog.github.io/BananaLinux/save-mover/)와 함께 공개한 [Banana Theme Studio](https://jorrefog.github.io/BananaLinux/theme-studio/)(`tools/theme-studio/`) |
| `docs/` | [ARCHITECTURE.md](docs/ARCHITECTURE.md), [EMULATORS.md](docs/EMULATORS.md), [FIRST-BOOT.md](docs/FIRST-BOOT.md), [COMPANIONS.md](docs/COMPANIONS.md), [MAKE-A-THEME.md](docs/MAKE-A-THEME.md), [THEMES.md](docs/THEMES.md), [THEME-EDITOR.md](docs/THEME-EDITOR.md), [PERFORMANCE-0.5.0.md](docs/PERFORMANCE-0.5.0.md), [ROADMAP.md](docs/ROADMAP.md) |

<a id="credits"></a>
<img src="docs/img/readme/h-credits.png" width="100%" alt="">

## 커뮤니티와 기여자

BananaOS를 만드는 사람들입니다. 설정 › 시스템 › 제작진에서도 확인할 수 있습니다.

- **개발:** JorreFog(유지보수) · jesussaves-ai · marlupatrocinio
- **번역:** Majirefy(简体中文, 중국어 간체) · Vladislav (LVD) 및 Ruslan (Nestrahoff)(Русский, 러시아어) · Olympicus(Italiano, 이탈리아어) · HANHITSI(Suomi, 핀란드어) · Pixelado Dev(Español, 스페인어)
- **QA:** Duncan · Majirefy · Smizzle · nigel777 · v(QA 및 커뮤니티 운영)
- **UI/UX:** Numberjerry

도움 주신 분들:

- 러시아어(Русский)를 번역해 준 Vladislav (LVD)와 Ruslan (Nestrahoff).
- 이탈리아어(Italiano)를 번역해 준 Olympicus.
- 핀란드어(Suomi)를 번역해 준 HANHITSI.
- 스페인어(Español)를 번역해 준 Pixelado Dev.
- 중국어 간체(简体中文)를 번역해 준 Majirefy. 글꼴은 TakWolf의 [Fusion Pixel Font](https://github.com/TakWolf/fusion-pixel-font)(缝合像素字体)입니다. BananaOS를 다른 언어로 번역하려면 번역 문서를 요청하세요. `tools/lang-from-docx.py`가 완성된 번역 문서를 `ui/assets/lang/<language>.tsv`로 변환합니다.
- jesussaves-ai: Windows, Linux, macOS용 카드 기록 도구 [BananaLinux Flasher](https://github.com/jesussaves-ai/banana-linux-flasher), BananaOS의 PS1 게임 패널, 게임 패널의 유휴 화면 밝기 조절, 마이크 경로 설정, 초기화 메뉴.
- casualducko: LÖVE 앱(eReaderDS)의 두 패널 출력에 필요한 제로 카피 패치.
- swouapiy: 부팅 애니메이션을 역재생하는 종료 애니메이션.
- 포켓몬 도우미는 Lidor Itzhari(lidor30)의 듀얼 화면 안드로이드 휴대기용 앱 [PokeDaisy](https://github.com/lidor30/pokedaisy)에서 영감을 받았습니다. BananaOS의 도우미는 문서화된 게임 데이터를 바탕으로 자체 개발했습니다.
- 메뉴는 BananaOS의 출발점인 [ROCKNIXDS](https://github.com/JorreFog/ROCKNIXDS)의 ROCKNIXDS Pixel을 사용합니다. Banana 로고는 BananaUI의 바나나 송이를 픽셀 아트로 다시 그렸습니다.
- RG DS의 커널 지원, 디바이스 트리와 드라이버는 [ROCKNIX](https://rocknix.org)에서 가져왔습니다. DS 에뮬레이션은 Exophase의 DraStic([SuperDrastic](https://github.com/JorreFog/SuperDrastic))과 [melonDS](https://melonds.kuribo64.net/) 코어(BananaDS)를 사용합니다.
- BananaOS를 많은 사람에게 소개해 준 [Retro Game Corps](https://www.youtube.com/@RetroGameCorps), [forthenext](https://www.youtube.com/@forthenext), [Trenton Faykus](https://www.youtube.com/@trentonfaykus), 그리고 영감을 준 GammaOS.

### 개발과 AI

원본 코드, 테스트 및 문서의 상당 부분은 Claude를 코딩 보조 도구로 사용해 개발했습니다. 유지보수 담당자가 개발을 지휘하고 검토하며 실제 기기에서 테스트합니다. 버그 제보와 기여를 환영합니다.

### 라이선스

BananaOS는 MIT 라이선스를 따릅니다([LICENSE](LICENSE)). 함께 배포하는 구성 요소에는 각자의 라이선스가 적용되며 [THIRD_PARTY.md](THIRD_PARTY.md)에 정리돼 있습니다. BananaOS에는 게임, ROM, BIOS 파일이 포함되지 않습니다.

<p align="center"><a href="https://discord.gg/3wf73cK2Qq"><b>질문, 버그 제보, 설정 공유는 Discord에서</b></a></p>
