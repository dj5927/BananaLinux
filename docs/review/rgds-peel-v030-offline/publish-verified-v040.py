#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicitly authorized publish of the one verified RG .40 draft; no feed writes."""
import json
import os
import re
import time
import urllib.error
import urllib.request

REPO='dj5927/BananaLinux'
TAG='v0.8.0.40'
SOURCE='0f21e283e8273b6b252a1c05f1b72703c41034b2'
ID=492479173
UPLOAD_RUN=51011509974
UPLOAD_HEAD="e94988b6cafd0921e9cf7251594112d35fdf18e8"
ARTIFACTS={'banana-rgds-0.8.0.40.update.tar': (628418560, 'f478eceb8d21190282ea91cc09c9a35031a97579c5ed05bc679adc1050ea9ef1'), 'SHA256SUMS-512-rgds.txt': (98, 'd4ac079f29813489025fc0d107a3258fc42c9b5c288513ac701014cda3c7fd27'), 'banana-rgds-plus-0.8.0.40.update.tar': (628449280, '1691027a644ef8b3926e4ae16c196a67b0f5f00a27fbdc3f39ece72737c9f551'), 'SHA256SUMS-512-rgds-plus.txt': (103, '25da108dcb013cf39fbeb00a6caebb49e07f0d8e04e8ef0ea0575b3d4dc8e23a')}
EXPECTED_BODY='## Peel 3DS 0.3.0 오프라인 시험판\n\n- RG DS와 RG DS Plus용 파일입니다. 이 OTA를 설치하면 Peel 3DS 처음 실행에도 Wi-Fi나 별도 파일이 필요 없습니다.\n- OpenGL 전용이며 기존 저장 파일과 이전 설치본은 지우지 않습니다. 실기 게임 플레이와 실험용 Vulkan은 확인하지 않았습니다.\n- 검증된 소스: https://github.com/dj5927/BananaLinux/commit/0f21e283e8273b6b252a1c05f1b72703c41034b2\n- GPL 대응 소스, 고지 및 정확한 입력: https://github.com/dj5927/BananaLinux/tree/0f21e283e8273b6b252a1c05f1b72703c41034b2/docs/review/rgds-peel-v030-offline\n- 공식 Peel 0.3.0 대응 소스: https://github.com/ievy3/Peel-3DS/releases/download/v0.3.0/Peel-3DS-v0.3.0-source.tar.gz (SHA-256 303c66e3338fe23d584dd3a5107d1940c7a215b4247d03b459fa83937156268d)\n'
API="https://api.github.com/repos/"+REPO

class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
AUTH_OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def gh_request(path, method="GET", data=None):
 h={"Accept":"application/vnd.github+json","Authorization":"Bearer "+os.environ["GH_TOKEN"],
    "User-Agent":"BananaLinux-RG-Public-Gate","X-GitHub-Api-Version":"2026-03-10"}
 if data is not None:h["Content-Type"]="application/json"
 q=urllib.request.Request(API+path,headers=h,method=method,
       data=None if data is None else json.dumps(data).encode())
 return AUTH_OPENER.open(q,timeout=20)
def api(path, method="GET", data=None):
 try:
  with gh_request(path,method,data) as r:
   assert r.status==200
   return json.load(r)
 except urllib.error.HTTPError as e:
  if e.code in (502,503,504):
   raise TimeoutError(f"GitHub temporary HTTP {e.code}") from None
  raise RuntimeError(f"GitHub HTTP {e.code} for {method} {path}") from None

def read_optional_ref(path, public=False, transient=False):
 # Do not leak a private token to the public-proof API call.
 try:
  if public:
   q=urllib.request.Request(API+path,headers={"Accept":"application/vnd.github+json",
      "User-Agent":"BananaLinux-RG-Public-Proof","X-GitHub-Api-Version":"2026-03-10"})
   r=AUTH_OPENER.open(q,timeout=15)
  else:r=gh_request(path)
  with r:
   assert r.status==200
   return json.load(r)
 except urllib.error.HTTPError as e:
  if e.code==404:return None
  if public and transient and e.code in (502,503,504):return None
  raise RuntimeError(f"GitHub validation failed with HTTP {e.code}.") from None

def tag_target(public=False,transient=False):
 r=read_optional_ref(f"/git/ref/tags/{TAG}",public,transient)
 if r is None:return None
 assert r["ref"]=="refs/tags/"+TAG
 x=r["object"]
 for _ in range(4):
  assert re.fullmatch(r"[a-f0-9]{40}",x["sha"])
  if x["type"]=="commit":return x["sha"]
  if x["type"]!="tag":raise RuntimeError("Unexpected release tag type")
  nxt=read_optional_ref("/git/tags/"+x["sha"],public,transient)
  if nxt is None:return None
  x=nxt["object"]
 raise RuntimeError("Unexpected tag reference depth")

def inventory(release):
 assert isinstance(release["assets"],list)
 return {a["name"]:(a["size"],a["digest"].removeprefix("sha256:"))
         for a in release["assets"] if a["state"]=="uploaded" and (a.get("digest") or "").startswith("sha256:")}

def check(r, unpublished, original=None):
 assert r["id"]==ID and r["tag_name"]==TAG and r["target_commitish"]==SOURCE
 assert r["draft"] is unpublished and r["prerelease"] is True
 assert (r["published_at"] is None) is unpublished
 assert r["body"]==EXPECTED_BODY
 assert len(r["assets"])==len(ARTIFACTS) and inventory(r)==ARTIFACTS
 if original is not None:
  assert [r["name"],r["body"]]==[original["name"],original["body"]]
  assert {(a["id"],a["name"]) for a in r["assets"]}=={(a["id"],a["name"]) for a in original["assets"]}

def baseline_identity(r):
 return (r["id"],r["tag_name"],r["target_commitish"],r["draft"],r["prerelease"],r["name"],r["body"],
         sorted((a["id"],a["name"],a["state"],a["size"],a.get("digest")) for a in r["assets"]))

def publish():
 assert os.environ["GITHUB_REPOSITORY"]==REPO
 run=read_optional_ref(f"/actions/runs/{UPLOAD_RUN}",public=True)
 assert run is not None, "Verified upload run is not publicly reachable"
 assert run["id"]==UPLOAD_RUN and run["head_sha"]==UPLOAD_HEAD
 assert run["status"]=="completed" and run["conclusion"]=="success"
 assert run["repository"]["full_name"]==REPO and run["head_branch"]=="review/rgds-peel-v040-resume-draft"
 old39=baseline_identity(api("/releases/tags/v0.8.0.39"))
 stable=baseline_identity(api("/releases/latest"))
 assert old39[1]=="v0.8.0.39" and old39[4] is True and stable[1]!=TAG and stable[4] is False
 d=api(f"/releases/{ID}");check(d,unpublished=True)
 assert tag_target() in (None,SOURCE)
 assert read_optional_ref(f"/releases/tags/{TAG}",public=True) is None
 # The sole mutation. If transport is ambiguous, never PATCH twice blindly.
 try:
  updated=api(f"/releases/{ID}",method="PATCH",data={"draft":False,"prerelease":True,"make_latest":"false","target_commitish":SOURCE})
  check(updated,unpublished=False,original=d)
 except (OSError,urllib.error.URLError,TimeoutError):
  print("Publish response unavailable; doing read-only checks, not resending.")
 for _ in range(10):
  shown=read_optional_ref(f"/releases/tags/{TAG}",public=True,transient=True)
  target=tag_target(public=True,transient=True)
  if target not in (None,SOURCE):
   raise RuntimeError("New release tag did not resolve to the reviewed applied source")
  if shown is not None:
   check(shown,unpublished=False,original=d)
   if target==SOURCE:break
  time.sleep(5)
 else:
  raise RuntimeError("Public gateway could not verify release and exact tag; do not repeat PATCH without checking")
 assert baseline_identity(api("/releases/tags/v0.8.0.39"))==old39
 assert baseline_identity(api("/releases/latest"))==stable
 print(f"Public prerelease id {ID}; verified all four assets; tag {TAG} -> {SOURCE}; .39 and stable unchanged.")
 print(shown["html_url"])
if __name__=="__main__":
 publish()
