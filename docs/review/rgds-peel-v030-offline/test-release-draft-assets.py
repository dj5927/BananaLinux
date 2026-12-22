#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""No-network control-flow tests for the one-time RG draft lane."""
import contextlib,hashlib,io,os,pathlib,tempfile,runpy,shutil,sys,zipfile
from unittest.mock import patch
from types import SimpleNamespace
D=pathlib.Path(__file__).resolve().parent
m=runpy.run_path(str(D/"release-draft-assets.py"))
g=m["main"].__globals__
def exercise(mode):
 with tempfile.TemporaryDirectory(dir=D) as t:
  t=pathlib.Path(t); spec={}; zips={}; published=False; wrote=[]; items=[]; assets=[]
  la={"id":100,"tag_name":"v0.8.0.39","target_commitish":"prior","draft":False,"prerelease":True,"assets":[]}
  stable=dict(la,id=10,tag_name="v0.7.26",prerelease=False)
  def hash(data):return hashlib.sha256(data).hexdigest()
  for i,b in enumerate(("rgds","rgds-plus"),1):
   tar=f"banana-{b}-{g['TAG'][1:]}.update.tar"; s=f"SHA256SUMS-512-{b}.txt"
   x=b.encode()*3; note=f"{hash(x)}  {tar}\n".encode(); arc=t/f"{i}.zip"
   with zipfile.ZipFile(arc,"x") as z:
    z.writestr(tar,x);z.writestr(s,note)
   zips[i]=arc;size,sha=g["fingerprint"](arc)
   spec[b]=(i,b,size,sha,len(x),hash(x),len(note),hash(note))
   items.append({"id":i,"name":b,"size_in_bytes":size,"digest":"sha256:"+sha,"expired":False})
  def api(p,**kw):
   if p.startswith("/actions/runs/") and p.endswith("/artifacts"):
    return {"total_count":2,"artifacts":items}
   if p.startswith("/actions/runs/"):return {"id":g["QA_RUN"],"status":"completed","conclusion":"success",
     "head_sha":("wrong" if mode=="wrong-sha" else g["QA_SHA"]),"head_branch":"review/rgds-peel-v030-offline-qa",
     "repository":{"full_name":g["REPO"]}}
   if p=="/releases/tags/v0.8.0.39":return la
   if p=="/releases/latest":return stable
   if p=="/git/ref/tags/v0.8.0.40":
    assert mode!="existing-tag"
    return None
   if p.startswith("/releases?"):
    return [dict(la,tag_name=g["TAG"])] if mode=="existing-draft" else [la,stable]
   if p=="/releases" and kw.get("method")=="POST":
    d=kw["data"]
    assert d["draft"] is True and d["prerelease"] is True and d["make_latest"]=="false" and d["target_commitish"]==g["SOURCE"]
    wrote.append("draft")
    return dict(d,id=300,published_at=None,assets=[])
   if p=="/releases/300":return {"id":300,"draft":True,"prerelease":True,"published_at":None,"tag_name":g["TAG"],"target_commitish":g["SOURCE"],"assets":assets,"html_url":"draft"}
   raise AssertionError("unexpected API "+p)
  def load_artifact(i,local,_):
   shutil.copy2(zips[i],local)
   if mode=="wrong-archive" and i==1:local.write_bytes(b"bad")
  def upload(d,path):
   assert d["draft"];sz,h=g["fingerprint"](path)
   a={"state":"uploaded","name":path.name,"size":sz,"digest":"sha256:"+h};assets.append(a);wrote.append(path.name)
   return a
  with patch.object(shutil,"disk_usage",return_value=SimpleNamespace(free=4*1024**3)),patch.dict(os.environ,{"GITHUB_REPOSITORY":g["REPO"],"RUNNER_TEMP":str(t)}),patch.dict(g,dict(FILES=spec,api=api,upload=upload,load_artifact=load_artifact)):
   try:
    with contextlib.redirect_stdout(io.StringIO()):m["main"]()
   except (AssertionError,zipfile.BadZipFile):
    assert mode!="good" and not wrote,(mode,wrote)
   else:
    assert mode=="good" and len(wrote)==5,(mode,wrote)
for v in ("good","wrong-sha","wrong-archive","existing-tag","existing-draft"):exercise(v)
print("No-network fixtures passed: verified stage only; rejects wrong source, malformed archive, existing draft or tag before mutation.")
