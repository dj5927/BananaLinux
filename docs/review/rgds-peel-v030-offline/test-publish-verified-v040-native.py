#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""No-network simulation of exact publish-only policy and public verification."""
import contextlib,io,os,pathlib,runpy,urllib.error
from unittest.mock import patch
m=runpy.run_path(str(pathlib.Path(__file__).with_name("publish-verified-v040-native.py")))
g=m["publish"].__globals__
def testcase(mode):
 mutates=[]
 draft={"id":g["ID"],"tag_name":g["TAG"],"target_commitish":g["SOURCE"],"draft":True,"prerelease":True,
       "published_at":None,"name":"RG .40","body":g["EXPECTED_BODY"],"html_url":"https://example.invalid/official-simulated",
       "assets":[{"id":i,"name":n,"state":"uploaded","size":sz,"digest":"sha256:"+h}
                 for i,(n,(sz,h)) in enumerate(g["ARTIFACTS"].items(),1)]}
 if mode=="wrong-draft-source":draft["target_commitish"]="c"*40
 if mode=="bad-hash":draft["assets"][0]["digest"]="sha256:"+"4"*64
 if mode=="additional-asset":draft["assets"].append(dict(draft["assets"][-1]))
 old39=dict(draft,id=39,tag_name="v0.8.0.39",target_commitish="b"*40,draft=False,body="prior .39")
 stable=dict(old39,id=26,tag_name="v0.7.26",prerelease=False,body="last stable")
 def public_release():
  return dict(draft,published_at="2026-12-22T08:00:00Z",draft=False)
 def api(path,**opts):
  method=opts.get("method","GET")
  if method=="PATCH":
   assert path==f"/releases/{g['ID']}"
   assert opts["data"]=={"draft":False,"prerelease":True,"make_latest":"false","target_commitish":g["SOURCE"]}
   mutates.append(path)
   if mode=="response-lost":raise urllib.error.URLError("simulated lost response after write")
   return public_release()
  assert method=="GET"
  if path==f"/releases/{g['ID']}":return draft
  if path=="/releases/tags/v0.8.0.39":return old39
  if path=="/releases/latest":
   return dict(stable,body="changed") if mode=="stable-changed" and mutates else stable
  if path==f"/actions/runs/{g['UPLOAD_RUN']}":
   return {"id":g["UPLOAD_RUN"],"head_sha":g["UPLOAD_HEAD"],"status":"completed","conclusion":("failure" if mode=="draft-not-ready" else "success"),"repository":{"full_name":g["REPO"]},"head_branch":"review/rgds-peel-v040-resume-draft"}
  raise AssertionError("Unexpected call:"+path)
 def optional(path,public=False,transient=False):
  if path.startswith("/git/ref/"):
   if not mutates and mode!="wrong-existing-tag":return None
   return {"ref":f"refs/tags/{g['TAG']}","object":{"type":"tag","sha":"a"*40}}
  if path=="/git/tags/"+"a"*40:
   return {"object":{"type":"commit","sha":("b"*40 if mode in ("wrong-existing-tag","wrong-new-tag") else g["SOURCE"])}}
  if path==f"/releases/tags/{g['TAG']}":
   if mode=="already-public":return public_release()
   if mode=="draft-visible-by-tag" and not mutates:return draft
   return public_release() if mutates else None
  raise AssertionError("Unexpected optional GET "+path)
 after_one=mode in ("wrong-new-tag","stable-changed")
 passes=mode in ("good","response-lost","draft-visible-by-tag")
 with patch.dict(os.environ,{"GITHUB_REPOSITORY":g["REPO"]}),patch.dict(g,{"api":api,"read_optional_ref":optional}),patch.object(g["time"],"sleep",return_value=None):
  try:
   with contextlib.redirect_stdout(io.StringIO()) as o:m["publish"]()
  except (AssertionError,RuntimeError):
   assert not passes and len(mutates)==int(after_one),(mode,mutates)
  else:
   assert passes and len(mutates)==1 and "verified all four assets" in o.getvalue(),(mode,mutates)
for v in ("good","response-lost","draft-visible-by-tag","wrong-draft-source","bad-hash","additional-asset","wrong-existing-tag","wrong-new-tag","draft-not-ready","already-public","stable-changed"):
 testcase(v)
print("Publish-only proofs: 11/11; at most one PATCH, exact numeric ID, exact authorized tag, checked public digest and unchanged stable/.39; no feed.")
