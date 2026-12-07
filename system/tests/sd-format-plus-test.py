import fcntl, importlib.util, os, tempfile
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('plusformat',Path('sd-format.py').resolve())
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
with tempfile.TemporaryDirectory(prefix='banana-tf2-fixture-') as tmp:
    t=Path(tmp)
    def put(p,s):
        f=t/p.lstrip('/');f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s);return f
    def mapped(p):
        s=str(p);return t/s.lstrip('/') if s.startswith(('/sys/','/proc/','/etc/','/data/')) else Path(s)
    def mkdisk(n,host,partnumbers):
        name='mmcblk'+str(n)
        bd=t/'sys/class/block'/name;bd.mkdir(parents=True)
        d=t/f'sys/devices/mmc_host/mmc{host}/mmc{host}:0001';d.mkdir(parents=True)
        (bd/'device').symlink_to(d)
        for rel,val in [('device/type','SD'),('device/cid','cid'+str(n)),('diskseq','10'),('size','2097152'),('dev','179:'+str(n*32)),('ro','0')]:
            (bd/rel).write_text(val)
        for pn in partnumbers:
            p=t/'sys/dev/block'/str(179*0+179)
            p=p.with_name('179:'+str(n*32+pn));p.parent.mkdir(parents=True,exist_ok=True)
            p.symlink_to(bd/(name+'p'+str(pn)))
    # Deliberately reverse the usual enumeration: mmcblk1 is TF1.
    mkdisk(1,0,(1,2,3,4));mkdisk(0,2,(1,))
    def reader(host,addr):
        node=put(f'/device-tree/mmc@{addr}/cd-gpios','')
        link=t/f'sys/class/mmc_host/mmc{host}/device/of_node'
        link.parent.mkdir(parents=True);link.symlink_to(node.parent)
        return node,link
    detect,tf2=reader(2,'fe2c0000')
    tf1detect,tf1=reader(0,'fe2b0000')
    put('/etc/banana/board','rgds-plus')
    m.RUN=t/'run';m.RUN.mkdir();m.PLAN=m.RUN/'plan';m.TOKEN=m.RUN/'token';m.MEDIA=t/'media'
    (m.RUN/'disk').write_text('/dev/mmcblk1')
    info='1 0 179:34 / / ro - squashfs /dev/root ro\n2 1 179:36 / /data rw - exfat /dev/mmcblk1p4 rw\n'
    put('/proc/self/mountinfo',info)
    def reject():
        try:m.probe()
        except RuntimeError:return
        raise AssertionError('unsafe TF2 target accepted')
    with patch.object(m,'Path',mapped),patch.object(m.shutil,'which',return_value='/fixture/tool'),patch.object(m.subprocess,'run') as run:
        run.return_value.returncode=1
        plan=m.probe()
        assert plan['card']['name']=='mmcblk0' and plan['root']['name']=='mmcblk1' and plan['host']=='mmc2'
        detect.unlink();reject();detect.touch()
        peer,link=reader(3,'fe2c0001')
        assert m.probe()==plan
        link.unlink();link.symlink_to(tf2.resolve());reject();link.unlink()
        # A card booting from the physical TF2 must not offer TF1.
        tf1.unlink();tf1.symlink_to(detect.parent)
        tf2.unlink();tf2.symlink_to(tf1detect.parent)
        reject()
        tf1.unlink();tf1.symlink_to(tf1detect.parent)
        tf2.unlink();tf2.symlink_to(detect.parent)
        put('/proc/self/mountinfo',info.replace('179:34','179:1',1));reject()
        put('/proc/self/mountinfo',info.replace('179:36','179:1',1));reject()
        put('/proc/self/mountinfo',info+'3 1 179:1 / /data/saves rw - exfat /dev/mmcblk0p1 rw\n');reject()
        put('/proc/self/mountinfo',info)
        (t/'sys/class/block/mmcblk0/diskseq').write_text('11')
        with patch.object(m,'reset_layout',side_effect=AssertionError('card replacement reached writes')):
            try:m.format_card(plan,'exfat')
            except RuntimeError:pass
            else:raise AssertionError('changed card accepted')
        (t/'sys/class/block/mmcblk0/diskseq').write_text('10')
        events=[]
        def command(*args):
            events.append(args)
            assert 'emmc-media' not in args[0]
            if args[0].endswith('/sd2'):
                with (m.RUN/'sd-media.lock').open('a') as lock:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with patch.object(m,'cmd',side_effect=command),patch.object(m,'reset_layout',return_value='/dev/mmcblk0p1') as reset:
            with patch.object(m.sys,'argv',['sd-format','probe']):m.main()
            token=m.TOKEN.read_text().strip()
            with patch.object(m.sys,'argv',['sd-format','format','exfat','ERASE-ENTIRE-SD',token]):m.main()
            reset.assert_called_once_with(plan,'exfat')
        assert events[-1]==(str(m.TOOLS/'sd2'),'scan') and (m.RUN/'sd-format-status').read_text().strip()=='done exfat'
print('PASS TF2 physical host check, reversed enumeration, TF1 root and data protection, changed disk, success rescan without eMMC or media lock')
