#!/usr/bin/env python3
"""Generate the public runtime/advanced options of the pinned DSCore as menu rows."""
import re
import sys
from pathlib import Path
src, dst = map(Path, sys.argv[1:])
sections={'video':'화면 · GPU','emu':'에뮬레이션','audio':'오디오 · 마이크','pad':'게임패드 · 터치','padhotkeys':'게임패드 단축키',
          'keys':'키보드 조작','hotkeys':'키보드 단축키','user':'DS 본체','cart':'게임 · 캐시','net':'통신',
          'paths':'파일 경로','loader':'펌웨어 메뉴','cheevos':'도전과제'}
labels={'video.gpu3d':'Vulkan 3D (libMali)','video.aa':'3D 안티앨리어싱','video.layout':'화면 배치',
 'video.screen':'주 화면','video.integer_scale':'정수 배율','video.lcd_grid':'LCD 격자','video.linear':'선형 필터',
 'video.vsync':'수직 동기화','video.pace':'프레임 페이싱','video.fps_overlay':'속도 표시','video.adaptive':'자동 3D 해상도',
 'video.rga_scaling':'RGA 2D 스케일링','video.panel_filter':'화면 필터','video.screen_shader':'셰이더','video.ds_2d_effect':'2D 합성 효과','video.bezel':'화면 테두리','video.render_scale':'Vulkan 3D 내부 해상도','video.gpu_present':'GPU 패널 합성',
 'audio.enabled':'소리 출력','audio.volume':'게임 음량','audio.native_rate':'기기 출력 주파수','audio.buffer_size':'오디오 버퍼 (ms)',
 'audio.mic':'마이크','audio.mic_gain':'마이크 증폭','audio.mic_gate':'마이크 노이즈 차단',
 'emu.jit':'CPU JIT','emu.timing':'CPU 타이밍','emu.speed':'게임 속도 (%)','emu.idle_skip':'CPU 유휴 루프 생략',
 'emu.frameskip':'프레임 생략','emu.frameskip_mode':'생략 방식','emu.frameskip_capture':'캡처 프레임 생략',
 'emu.ff_speed':'빨리감기 배속','emu.ff_skip':'빨리감기 화면 생략','emu.fast_forward':'시작 시 빨리감기',
 'pad.stick_dpad':'스틱을 방향키로','pad.stick_face':'스틱을 버튼으로','pad.stick_deadzone':'스틱 데드존',
 'pad.stylus_axis':'터치 펜 스틱','pad.stylus_button':'터치 입력 버튼','pad.stylus_speed':'터치 펜 속도',
 'user.language':'본체 언어','user.nickname':'본체 닉네임','user.message':'본체 메시지',
 'user.birthday_month':'생일 월','user.birthday_day':'생일 일','user.colour':'본체 색상 번호',
 'cart.cache':'압축 ROM 보존','cart.cache_mb':'압축 ROM 캐시 한도 (MB)','cart.preload':'ROM 메모리 선로딩',
 'net.mode':'통신 방식','net.dns':'통신 DNS','cheevos.enabled':'도전과제 켜기'}
enums={'video.layout':'vertical|horizontal|single|pip|dominant_v|dominant_h',
 'video.screen':'top|bottom','video.integer_scale':'off|under|over','video.pip_corner':'tl|tr|bl|br',
 'video.seam':'dark|blend|blend_linear','video.chunky':'false|mean|extreme|mode|tl|min|max',
 'video.render_scale':'1|2|3|4|5','video.panel_filter':'auto|linear|nearest|lcd','video.screen_shader':'off|sharp_bilinear|bilinear|nearest','video.ds_2d_effect':'off|sharp|smooth|crisp','video.bezel':'off|thin|classic','video.pace':'auto|display|free','emu.realtime':'off|rr|fifo',
 'emu.pacing':'auto|sleep|busy','emu.thread_layout':'auto|off','emu.timing':'fast|exact','emu.limiter':'auto|off|30|60|120|144|240',
 'emu.frameskip_mode':'adaptive|fixed','emu.ff_speed':'0|2|3|4|5|6|8','cart.cache':'keep|session','cart.preload':'auto|true|false',
 'pad.analog':'auto|off|left|right|dual','pad.analog_layout':'auto|packed|extended','pad.stick_dpad':'none|left|right','pad.stick_face':'none|left|right','pad.stylus_axis':'none|left|right','pad.face_fix':'off|auto',
 'net.mode':'off|auto|host|guest|twin|internet','net.dns':'wiimmfi|wiilink|host',
 'user.language':'0|1|2|3|4|5|6|7'}
ranges={'video.lcd_grid':'0:1:0.1','video.pip_scale':'0.1:1:0.05','video.pip_alpha':'0:1:0.05',
 'video.pip_touch_hold':'0:600:5','video.dominant_threshold':'0.1:0.9:0.05','video.chunky_threshold':'0:255:5',
 'audio.latency_frames':'0:16:1','net.input_delay':'0:20:1','net.twin_wait_ms':'1000:120000:1000','pad.analog_deadzone':'0:30000:500','pad.analog_sensitivity_left':'10:300:5','pad.analog_sensitivity_right':'10:300:5','audio.volume':'0:100:5','audio.mic_gain':'0:4:0.05','audio.mic_gate':'0:30:1','emu.speed':'25:400:5',
 'emu.ff_skip':'0:10:1','emu.frameskip':'0:3:1','emu.idle_skip':'0:2:1','emu.host_cores':'0:4:1',
 'emu.rt_priority':'1:20:1','pad.stick_deadzone':'0:32767:500','pad.stylus_speed':'0.5:20:0.5',
 'pad.stylus_size':'1:16:1','pad.stylus_hide':'0:600:5','user.birthday_month':'1:12:1','user.birthday_day':'1:31:1',
 'user.colour':'0:15:1','cart.cache_mb':'0:16384:128'}
reserved=set('video.dual_window video.fullscreen video.scale video.layout video.layout_cycle video.pip_corner video.pip_scale video.pip_alpha video.pip_touch_hold video.dominant_ratio video.dominant_threshold video.screen_gap video.gpu_present video.sink audio.driver video.disp video.fbdev net.mac_suffix cheevos.helper cheevos.list paths.saves paths.states paths.cache padhotkeys.modifier padhotkeys.pause padhotkeys.quit'.split())
# Hide unsupported single-display, launcher-managed, obsolete or duplicated
# settings. Existing ini files are not migrated or altered.
omit=set('''
 emu.autosave emu.autoload emu.autosave_png video.fps pad.stylus_stick
 paths.dsi_shortcuts pad.stylus_dpad pad.padhotkeys.lid.alt
 padhotkeys.layout_next padhotkeys.layout_prev padhotkeys.pip_corner_next
 hotkeys.layout_next hotkeys.layout_prev hotkeys.pip_corner_next hotkeys.fullscreen
'''.split())
tabs={
 'video':'화면', 'emu':'게임', 'audio':'소리', 'input':'조작', 'system':'본체', 'advanced':'고급',
}
# Deliberate allowlist: newly discovered upstream knobs don't clutter the
# everyday tabs. Keep legacy filters and practical low-level tuning in Advanced.
primary={
 'video': 'video.gpu3d video.render_scale video.rga_scaling video.screen_shader video.panel_filter video.ds_2d_effect video.bezel video.adaptive video.aa video.screen video.integer_scale video.fps_overlay'.split(),
 'emu': 'emu.frameskip emu.frameskip_mode emu.ff_speed emu.limiter emu.speed emu.dsi_enhanced'.split(),
 'audio': 'audio.enabled audio.volume audio.mic audio.mic_gain audio.buffer_size'.split(),
 'input': 'pad.stick_dpad pad.stick_face pad.stick_deadzone pad.stylus_axis pad.stylus_button pad.stylus_speed pad.stylus_size pad.stylus_hide'.split(),
 'system': 'user.language user.nickname user.message user.birthday_month user.birthday_day user.colour net.mode cheevos.enabled'.split(),
}
labels.update({
 'pad.stylus_size':'터치 펜 크기', 'pad.stylus_hide':'터치 펜 숨김 대기', 'emu.dsi_enhanced':'DSi 향상 모드',
 'emu.limiter':'속도 제한', 'video.lcd_grid':'격자 강도 (자동 필터)', 'video.linear':'선형 보간 (자동 필터)',
})
values={}
section=''
for line in src.read_text(encoding='utf-8').splitlines():
    m = re.match(r'\[(\w+)\]', line)
    if m:
        section=m[1]
    else:
        m = re.match(r'(?:#\s*)?([a-z][\w]*(?:\.alt)?)\s*=\s*(.*?)\s*$',line)
        if not m or section not in sections:
            continue
        key=f'{section}.{m[1]}'
        value=re.split(r'(?:^|\s)#', m[2], maxsplit=1)
        values.setdefault(key,(value[0].strip(),value[1].strip() if len(value)>1 else ''))
values.update({'video.rga_scaling':('true','Direct panel output with Rockchip scaling. Nearest or integer scale uses SDL. Restart to apply.'),
 'video.panel_filter':('auto','Linear is bilinear. Integer scale uses nearest SDL; LCD adds a light scanline.'),
 'video.screen_shader':('sharp_bilinear','Scales both screens before output. Overrides Screen filter; integer scaling takes priority.'),
 'video.ds_2d_effect':('off','Original DSCore effect for text and sprites on the enhanced screen; Vulkan 2x+, integer scaling off.'),
 'video.bezel':('off','Decorates the edge of the game picture on both panels.'),
 'video.fps_overlay':('false','BananaOS on-screen emulation speed (% of normal).'),
 'video.render_scale':('2','Vulkan 3D internal integer resolution; not used with software 3D.'),
 'video.gpu3d':('true','Vulkan 3D (libMali); falls back to Software if Vulkan cannot start.'),
 'net.mode':('off','Online mode'), 'net.dns':('wiimmfi','DNS preset')})
extras={
 'audio.latency_frames':'0','cheevos.badges':'','cheevos.helper':'','cheevos.list':'',
 'emu.dsi_camera_image':'','emu.dsi_enhanced':'false','keys.strum':'Return',
 'net.input_delay':'3','net.mac_suffix':'','net.twin_wait_ms':'60000',
 'pad.analog':'auto','pad.analog_deadzone':'6000','pad.analog_invert_y':'false',
 'pad.analog_layout':'auto','pad.analog_sensitivity_left':'100','pad.analog_sensitivity_right':'100',
 'pad.stylus_hold':'none','pad.stylus_button.alt':'none','pad.stylus_stick':'true',
 'paths.dsi_photos':'','paths.dsi_shortcuts':'','video.disp':'auto','video.fbdev':'auto',
 'hotkeys.restart.alt':'none',
}
# A portable release supports the modern spelling instead of a duplicate
# compatibility alias where applicable. GPU settings come first.
extras.pop('hotkeys.restart.alt')
values.update({k:(d,'') for k,d in extras.items()})
for key,default in {'hotkeys.slot_next':'F3','hotkeys.slot_prev':'F2','padhotkeys.fast_forward_toggle':'mod+rightshoulder','padhotkeys.mute':'none'}.items():
    values.setdefault(key,(default,''))
preferred={k:(tab,i) for tab, keys in primary.items() for i,k in enumerate(keys)}
output=[]
for k,(v,h) in values.items():
    if k in omit or k in reserved or (k.endswith('.alt') and k[:-4] in reserved.union(omit)):
        continue
    section,ident=k.split('.',1)
    if section=='paths' and v.startswith('/path/to/'):
        v=''
    v={'emu.ff_speed':'2','padhotkeys.fast_forward':'none','padhotkeys.fast_forward_toggle':'mod+rightshoulder',
       'padhotkeys.save_state':'mod++righttrigger','padhotkeys.load_state':'mod++lefttrigger',
       'padhotkeys.fps':'mod+leftshoulder','pad.face_fix':'off'}.get(k,v)
    mode='e:'+enums[k] if k in enums else 'n:'+ranges[k] if k in ranges else 'e:false|true' if v in ('false','true') else 't'
    tab=preferred.get(k,('advanced',0))[0]
    fallback=ident.replace('_',' ')
    if tab=='advanced' and k not in labels:
        fallback=f'{sections[section]} · {fallback}'
    output.append((tab,tabs[tab],k,labels.get(k,fallback),v,mode,h or "-"))
    if section in ('hotkeys','padhotkeys') and ident!='modifier' and not ident.endswith('.alt') and k+'.alt' not in values:
        output.append((tab,tabs[tab],k+'.alt',labels.get(k,fallback)+' (2)','none','t','Optional second binding.'))
output.sort(key=lambda row:(list(tabs).index(row[0]),preferred.get(row[2],('advanced',0))[1]))
dst.parent.mkdir(parents=True,exist_ok=True)
dst.write_text(''.join('\t'.join(r)+'\n' for r in output),encoding='utf-8')
assert len({row[2] for row in output})==len(output)
print(f'{len(output)} editable settings in {len(tabs)} tabs')
