## DSCore 0.9.4.2 시험판 · RG DS / RG DS Plus

- Nintendo DS의 전역·게임별 구동 에뮬레이터에 DSCore를 추가했습니다. 기본 Banana DS와 기존 NanoDS·SuperDrastic 선택은 바뀌지 않습니다.
- 게임 목록에서 X를 눌렀을 때 첫 화면은 BananaOS 그대로입니다. DSCore의 게임별·전역 설정과 게임 중 설정은 Pocket Native처럼 항목을 묶었습니다.
- 게임 중 F+L1 불러오기, F+L2 FPS, F+R1 저장, F+R2 빨리감기. F 없이 누르는 L/R 버튼은 그대로입니다.
- 새 DSCore는 이전 DSCore와 다른 저장 폴더를 사용합니다. ROM·세이브를 이전하거나 지우지 않고, 구버전 상태 저장도 자동으로 불러오지 않습니다. DSi 전용 게임은 Banana DS로 실행됩니다.
- 처음에는 소프트웨어 3D 1배를 사용합니다. Vulkan과 2배 이상은 별도 선택이며, 초기화에 실패하면 1배로 다시 시작합니다. CORE OS 측의 프레임 수치는 이 시험판에서 재현을 보장하지 않습니다.

기기의 시험 OTA에서 업데이트하세요. 안정 채널은 변경하지 않았습니다.
양 기종 A/B 설치·롤백과 가상 환경의 설정·핫키를 확인했습니다. 실제 상·하단 출력, 터치, 빨리감기 때의 입력·소리는 실기 확인 전입니다.

[DSCore 원본](https://github.com/kleinrein/rgds-core/tree/v0.9.4.2/dscore) · 대응 소스는 이 릴리스에 포함합니다. 게임 파일은 포함하지 않습니다.
