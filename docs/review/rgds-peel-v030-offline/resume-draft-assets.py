#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Upload approved exact assets to one previously-created empty draft only."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO="dj5927/BananaLinux"
TAG="v0.8.0.40"
SOURCE="0f21e283e8273b6b252a1c05f1b72703c41034b2"
QA_SHA="4193afa402eeeda4dc0cc95cfe559b379824aad1"
QA_RUN=51009997744
EXPECTED_DRAFT_ID=492479173
FILES={
 "rgds": (17526726792,"rgds-peel-offline-rgds-candidate",625757019,
          "67de444af6f4243e6b505af78292583bfa57a20d7383f81fc0f53f7acae369a8",
          628418560,"f478eceb8d21190282ea91cc09c9a35031a97579c5ed05bc679adc1050ea9ef1",
          98,"d4ac079f29813489025fc0d107a3258fc42c9b5c288513ac701014cda3c7fd27"),
 "rgds-plus": (17525384229,"rgds-peel-offline-rgds-plus-candidate",625788876,
               "37862525ce891f1d9c67d5752748993bde0191de7df2b2e3a1644bf5379bd70b",
               628449280,"1691027a644ef8b3926e4ae16c196a67b0f5f00a27fbdc3f39ece72737c9f551",
               103,"25da108dcb013cf39fbeb00a6caebb49e07f0d8e04e8ef0ea0575b3d4dc8e23a"),
}
MSG="""## Peel 3DS 0.3.0 오프라인 시험판

- RG DS와 RG DS Plus용 파일입니다. 이 OTA를 설치하면 Peel 3DS 처음 실행에도 Wi-Fi나 별도 파일이 필요 없습니다.
- OpenGL 전용이며 기존 저장 파일과 이전 설치본은 지우지 않습니다. 실기 게임 플레이와 실험용 Vulkan은 확인하지 않았습니다.
- 검증된 소스: https://github.com/dj5927/BananaLinux/commit/0f21e283e8273b6b252a1c05f1b72703c41034b2
- GPL 대응 소스, 고지 및 정확한 입력: https://github.com/dj5927/BananaLinux/tree/0f21e283e8273b6b252a1c05f1b72703c41034b2/docs/review/rgds-peel-v030-offline
- 공식 Peel 0.3.0 대응 소스: https://github.com/ievy3/Peel-3DS/releases/download/v0.3.0/Peel-3DS-v0.3.0-source.tar.gz (SHA-256 303c66e3338fe23d584dd3a5107d1940c7a215b4247d03b459fa83937156268d)
"""

class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self, *args, **kwargs): return None

OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
API="https://api.github.com/repos/"+REPO
def gh_request(path, *, method="GET", data=None):
 req=urllib.request.Request(API+path,headers={"Accept":"application/vnd.github+json",
    "Authorization":"Bearer "+os.environ["GH_TOKEN"],"User-Agent":"BananaLinux-RG-DraftOnly",
    "X-GitHub-Api-Version":"2026-03-10"},method=method,
    data=None if data is None else json.dumps(data).encode())
 if data is not None:req.add_header("Content-Type","application/json")
 return OPENER.open(req,timeout=20)
def api(path, *, expect=200, method="GET", data=None):
 try:
  with gh_request(path,method=method,data=data) as response:
   assert response.status==expect
   return json.load(response)
 except urllib.error.HTTPError as e:
  if expect==404 and e.code==404:return None
  raise RuntimeError(f"Unexpected GitHub API status {e.code} on {method} {path}.") from None
def fingerprint(p):
 with p.open("rb") as f:return p.stat().st_size,hashlib.file_digest(f,"sha256").hexdigest()
def stream_checked(stream,path,expected):
 size,digest=expected; h=hashlib.sha256();n=0
 with path.open("xb") as f:
  while payload:=stream.read(1024*1024):
   n+=len(payload);assert n<=size,"oversized artifact or asset"
   h.update(payload);f.write(payload)
 assert (n,h.hexdigest())==expected,"size or SHA-256 mismatch"
def load_artifact(id,local,expected):
 try:
  with gh_request(f"/actions/artifacts/{id}/zip") as response:
   assert response.status==200
   stream_checked(response,local,expected)
   return
 except urllib.error.HTTPError as e:
  if e.code not in (301,302,303,307,308):raise RuntimeError("Unable to download approved artifact id.") from None
  loc=e.headers.get("Location","")
  e.close()
 u=urllib.parse.urlsplit(loc)
 assert u.scheme=="https" and u.port in (None,443) and not (u.username or u.password)
 assert u.hostname and (u.hostname.endswith(".blob.core.windows.net") or u.hostname.endswith(".actions.githubusercontent.com") or u.hostname=="actions.githubusercontent.com")
 # The runner's repo token must never travel to the temporary signed CDN URL.
 try:
  with OPENER.open(urllib.request.Request(loc,headers={"Accept-Encoding":"identity"}),timeout=90) as response:
   assert response.status==200
   stream_checked(response,local,expected)
 except (OSError,urllib.error.URLError,ValueError):
  raise RuntimeError("Approved artifact CDN download failed; no draft was written.") from None
def asset_map(board,spec):
 _,_,_,_,ts,th,ss,sh=spec
 return {f"banana-{board}-{TAG[1:]}.update.tar":(ts,th), f"SHA256SUMS-512-{board}.txt":(ss,sh)}
def extract_archive(archive,destination,expected):
 with zipfile.ZipFile(archive) as z:
  infos=z.infolist()
  assert len(infos)==2 and {m.filename for m in infos}==set(expected)
  for m in infos:
   bits=(m.external_attr>>16)&0o170000
   assert not m.is_dir() and bits in (0,0o100000) and m.file_size==expected[m.filename][0]
   with z.open(m) as f:stream_checked(f,destination/m.filename,expected[m.filename])
def ensure_unchanged(old,cur):
 def identity(r):
  return r["id"],r["tag_name"],r["target_commitish"],r["draft"],r["prerelease"],sorted((a["id"],a["name"],a["size"],a.get("digest")) for a in r["assets"])
 assert identity(old)==identity(cur)
def draft_receipt(draft,expects=None):
 assert draft["draft"] is True and draft["prerelease"] is True and draft["published_at"] is None
 assert draft["tag_name"]==TAG and draft["target_commitish"]==SOURCE
 if expects is not None:
  assert len(draft["assets"])==len(expects)
  assert {a["name"]:(a["size"],a["digest"].removeprefix("sha256:")) for a in draft["assets"] if a["state"]=="uploaded"}==expects
def upload(draft,path):
 upload_url=draft["upload_url"]
 assert upload_url==f"https://uploads.github.com/repos/{REPO}/releases/{draft['id']}/assets{{?name,label}}"
 url=upload_url.split("{",1)[0]+"?"+urllib.parse.urlencode({"name":path.name})
 args=["curl","--proto","=https","--fail","--silent","--show-error",
       "--max-time","480","--config","-",
       "-H","Accept: application/vnd.github+json","-H","Content-Type: application/octet-stream",
       "--data-binary","@"+str(path),"--write-out","\n%{http_code}\n",url]
 token=os.environ["GH_TOKEN"]
 assert token and all(0x21<=ord(c)<=0x7e for c in token)
 header=json.dumps("Authorization: Bearer "+token)
 result=subprocess.run(args,input=f'header = {header}\n'.encode(),
                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
 rs=result.stdout.rsplit(b"\n",2)
 status=rs[-2].decode("ascii",errors="replace") if len(rs)==3 else ""
 if result.returncode or status!="201":
  raise RuntimeError(f"Upload failed for {path.name}; HTTP {status} (curl {result.returncode}), draft remains unpublished")
 return json.loads(rs[0])
def expected_empty_draft():
 # Only the exact draft ID created by the prior approved action is eligible.
 api(f"/git/ref/tags/{TAG}",expect=404)
 d=api(f"/releases/{EXPECTED_DRAFT_ID}");draft_receipt(d,{})
 assert d["id"]==EXPECTED_DRAFT_ID and d["body"]==MSG
 return d
def main():
 assert os.environ["GITHUB_REPOSITORY"]==REPO
 run=api(f"/actions/runs/{QA_RUN}")
 assert run["id"]==QA_RUN and run["status"]=="completed" and run["conclusion"]=="success"
 assert run["head_sha"]==QA_SHA and run["head_branch"]=="review/rgds-peel-v030-offline-qa"
 assert run["repository"]["full_name"]==REPO
 listed=api(f"/actions/runs/{QA_RUN}/artifacts")
 assert listed["total_count"]==2
 expected_empty_draft()
 before39=api("/releases/tags/v0.8.0.39"); stable=api("/releases/latest")
 with tempfile.TemporaryDirectory(prefix="rg-v040-draft-",dir=os.environ["RUNNER_TEMP"]) as t:
  work=Path(t); assert shutil.disk_usage(work).free>=3*1024**3
  all_assets={}
  for board,spec in FILES.items():
   id,name,sz,h,*_=spec
   a=next(a for a in listed["artifacts"] if a["id"]==id)
   assert (a["name"],a["size_in_bytes"],a.get("digest"),a["expired"])==(name,sz,"sha256:"+h,False)
   arc=work/f"{board}.zip";load_artifact(id,arc,(sz,h))
   assert fingerprint(arc)==(sz,h)
   per=asset_map(board,spec);extract_archive(arc,work,per);arc.unlink()
   tar,sums=per
   assert (work/sums).read_bytes()==f"{per[tar][1]}  {tar}\n".encode()
   all_assets.update(per)
  for name,ident in all_assets.items():assert fingerprint(work/name)==ident
  # Re-read the exact same draft immediately before the first upload.
  d=expected_empty_draft()
  print(f"Resuming known, empty, unpublished RG draft id {d['id']}",flush=True)
  for asset,ident in all_assets.items():
   a=upload(d,work/asset)
   assert (a["state"],a["name"],a["size"],a["digest"])==("uploaded",asset,ident[0],"sha256:"+ident[1])
  final=api(f"/releases/{d['id']}");draft_receipt(final,all_assets)
  ensure_unchanged(before39,api("/releases/tags/v0.8.0.39"))
  ensure_unchanged(stable,api("/releases/latest"))
  print("Verified four server-held assets, exact target .40 source, .39 and stable unchanged; draft only.")
  print(final["html_url"])
if __name__=="__main__":
 main()
