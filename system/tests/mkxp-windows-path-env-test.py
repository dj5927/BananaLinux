"""Verify common Windows save variables do not change the native save root."""
from pathlib import Path
import runpy
import tempfile

sup = runpy.run_path(str(Path(__file__).resolve().parents[2] /
    'system/rootfs/usr/libexec/banana/mkxp-supervisor.py'))
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for name in ('renamed Korean game', 'Unrelated RPG'):
        state = str(root / name)
        base = dict(BANANA_RPG_CONFIG=state, HOME=state, XDG_DATA_HOME=state,
                    BANANA_RPG_RUNTIME=str(root), BANANA_SA_ENTRY=state+'/Game.ini')
        for mode in sup['MODES']:
            env = sup['runtime_env'](base, root, mode)
            assert all(env[k] == state for k in ('APPDATA', 'LOCALAPPDATA', 'USERPROFILE'))
            assert env['HOME'] == env['XDG_DATA_HOME'] == state and 'APPDATA' not in base
        base['APPDATA'] = '/explicit/saves'
        assert sup['runtime_env'](base, root, 'ruby32')['APPDATA'] == '/explicit/saves'
        base['HOME'] = '/unrelated'
        assert 'USERPROFILE' not in sup['runtime_env'](base, root, 'ruby32')
    assert not list(root.iterdir())
print('PASS shared Windows save environment, per-game isolation and explicit overrides')
