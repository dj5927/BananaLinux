#!/usr/bin/env python3
"""Prepare a clean RG DS native port candidate from the exact previous port and upstream release."""
from pathlib import Path
import argparse, hashlib, re, shutil, subprocess, tarfile

OLD_SHA="2af253f845b2a1c38f466a3f0588658c1a3cb33b624b58111256fcbd9aa0697a"
NEW_SHA="cc0b292e10a0f9ad350c30476859229e90759e1cc4c48627bc724d2e94dfb5cf"

def check(path, expected):
    with path.open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==expected,path

def extract(archive, dest):
    dest.mkdir(parents=True,exist_ok=True)
    with tarfile.open(archive) as t:
        t.extractall(dest,filter="data")

def files(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).digest()
            for p in root.rglob("*") if p.is_file() and ".git" not in p.relative_to(root).parts}

def replace_once(s, before, after):
    assert s.count(before)==1,before
    return s.replace(before,after)

def resolve(p,fn):
    s,n=re.subn(r"^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n",
                lambda m:fn(m[1],m[2]),p.read_text(),flags=re.M|re.S)
    assert n==1,p
    p.write_text(s)

def prepare(old_zip,new_zip,work):
    check(old_zip,OLD_SHA);check(new_zip,NEW_SHA)
    work.mkdir(parents=True,exist_ok=False)
    old=work/"old-port";extract(old_zip,old)
    orig=work/"old-upstream";extract(old/"upstream-0.8.1.tar.gz",orig)
    a=orig/"kyuhachi-x-0.8.1";b=old/"kyuhachi-x-0.8.1-linux"
    new=work/"new-upstream";extract(new_zip,new)
    c=new/"kyuhachi-x-160bdd6fb8b495a315ee611459953db4d9035d63"
    d=work/"source";shutil.copytree(b,d)
    A,B,C=map(files,(a,b,c)); conflicts=[]
    for name in sorted(A.keys()|C.keys()):
        if A.get(name)==C.get(name):continue
        if name in C and A.get(name)==B.get(name):
            (d/name).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(c/name,d/name)
        elif name not in C and A.get(name)==B.get(name):
            (d/name).unlink()
        elif name in A and name in B and name in C:
            p=subprocess.run(["git","merge-file","-p",str(b/name),str(a/name),str(c/name)],capture_output=True)
            if p.returncode: conflicts.append(name)
            (d/name).write_bytes(p.stdout)
        else: raise ValueError(f"unreviewed overlap: {name}")
    assert set(conflicts)=={"src/app/main_setup.h","src/app/state_io.h","src/midi/kh_midi_fluid.cpp"},conflicts
    resolve(d/"src/app/main_setup.h",lambda a,b:a.replace(
        "        gh_fe_matchreg(pl, stem, par, hit, mp);\n","    "+b.lstrip()))
    def state(a,b):
        helper,sep,rest=b.partition("static void gh_apply_settings")
        assert sep and "gh_dual_want(gApp.ui_.g.dualscr)" in rest
        return helper+a+"#endif\n#if defined(__ANDROID__)\n    gh_dual_want(gApp.ui_.g.dualscr);   /* K-339: 전역 값만 */\n"
    resolve(d/"src/app/state_io.h",state)
    resolve(d/"src/midi/kh_midi_fluid.cpp",lambda a,b:a+"\n"+b)
    p=d/"src/app/res_prof.h"
    p.write_text(replace_once(p.read_text(),
        '    std::set<std::string> seen;\n    for (auto & d : ds)',
        '#if defined(__linux__) && !defined(__ANDROID__)\n'
        '    // Banana app files are read-only; user database has final precedence.\n'
        '    if (const char* home = getenv("BANANA_KYUHACHI_HOME"); home && home[0]==\'/\')\n'
        '        ds.push_back(aw::join(home, "db"));\n'
        '#endif\n    std::set<std::string> seen;\n    for (auto & d : ds)'))
    p=d/"src/app/res_prof.h"
    p.write_text(replace_once(p.read_text(),"    std::vector<std::string> ds, out; { const std::string bi = gApp.exedir + \"\\\\gamedb_ko.ini\"; if (plat::exists(bi)) out.push_back(bi); }","    std::vector<std::string> ds, out;\n    {\n        std::string bi = aw::join(gApp.exedir, \"gamedb_ko.ini\");\n#if defined(__linux__) && !defined(__ANDROID__)\n        // Native Banana launcher passes the exact read-only bundled database.\n        if (const char* file = getenv(\"BANANA_KYUHACHI_DB\"); file && file[0]=='/') bi = file;\n#endif\n        if (plat::exists(bi)) out.push_back(bi);\n    }"))
    # Same pinned DOSBox-X base. Preserve Linux compatibility and earlier PCM86 correction.
    extract(old/"dosbox-x-pinned.tar.gz",work)
    extract(old/"dosbox-and-build-overlay.tgz",work)
    for name,mirror in [
        ("dos/cdrom_image.cpp","dos/cdrom_image_K316.cpp"),
        ("hardware/snd_pc98/sound/adpcmc.c","hardware/snd_pc98/sound/adpcmc_K333.c"),
        ("hardware/snd_pc98/sound/adpcmg.c","hardware/snd_pc98/sound/adpcmg_K333.c")]:
        shutil.copy2(c/"core_mirror"/mirror,work/"core-linux"/name)
    script=(old/"compile.py").read_text()
    script=replace_once(script,"w=Path('/var/tmp/banana-kyuhachi-050')","w=Path(__file__).resolve().parent")
    script=replace_once(script,"max_workers=6","max_workers=4")
    (work/"compile.py").write_text(script)
    script=(old/"link.py").read_text()
    script+="\nraise SystemExit(result.returncode)\n"
    (work/"link.py").write_text(script)
    (work/"generated/gensei_build_id.h").write_text('#define GENSEI_BUILD_ID "banana-linux-v0.8.2-160bdd6"\n')
    # v0.8.2 introduces a CMake-generated header; our Linux host uses its exact version.
    (work/"generated/kh_version.h").write_text("#ifndef KH_VERSION_H\n#define KH_VERSION_H\n#define KH_VER_MAJOR 0\n#define KH_VER_MINOR 8\n#define KH_VER_PATCH 2\n#define KH_VER_BUILD 0\n#define KH_BUILD \"banana-linux\"\n#define KH_VER_BASE \"0.8.2\"\n#define KH_VERSION \"0.8.2\"\n#endif\n")
    print("Prepared 0.8.2 port candidate; 3 source overlaps resolved; core mirrors merged; build and runtime QA pending.")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("old_port","upstream","output"):p.add_argument(n,type=Path)
    a=p.parse_args();prepare(a.old_port.resolve(),a.upstream.resolve(),a.output.resolve())
