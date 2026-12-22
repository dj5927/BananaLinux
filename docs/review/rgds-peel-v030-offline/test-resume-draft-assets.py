#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Scoped recovery; test current signed bearer format without real auth."""
from pathlib import Path
import io,os,runpy,subprocess
from unittest.mock import patch
s=runpy.run_path(str(Path(__file__).with_name("resume-draft-assets.py")))
g=s["upload"].__globals__
assert g["EXPECTED_DRAFT_ID"]==492479173
baseline={"id":492479173,"tag_name":g["TAG"],"target_commitish":g["SOURCE"],"draft":True,"prerelease":True,
 "published_at":None,"body":g["MSG"],"assets":[],
 "upload_url":"https://uploads.github.com/repos/dj5927/BananaLinux/releases/492479173/assets{?name,label}"}
for name in ("valid","published","occupied","different-source","wrong-draft","edited-notes","existing-tag"):
 d=dict(baseline)
 if name=="published":d["draft"]=False
 if name=="occupied":d["assets"]=[{"name":"unexpected"}]
 if name=="different-source":d["target_commitish"]="changed"
 if name=="wrong-draft":d["id"]=42
 if name=="edited-notes":d["body"]="changed"
 def get(path,**kwargs):
  assert kwargs.get("method","GET")=="GET"
  if "/git/ref" in path:
   assert name!="existing-tag";return None
  assert path=="/releases/492479173"
  return d
 with patch.dict(g,{"api":get}):
  try:s["expected_empty_draft"]()
  except AssertionError:assert name!="valid"
  else:assert name=="valid"
mock_token="ghs_v2.fake.token-ABC_just_test"
def fake_curl(args,**options):
 assert not any(mock_token in x for x in args)
 assert options["input"]==f'header = "Authorization: Bearer {mock_token}"\n'.encode()
 assert "--location" not in args and args[-1].startswith("https://uploads.github.com/repos/dj5927/BananaLinux/releases/492479173/assets?")
 return subprocess.CompletedProcess(args,0,b'{"state":"uploaded"}\n201\n',b"")
with patch.dict(os.environ,{"GH_TOKEN":mock_token}),patch.object(subprocess,"run",side_effect=fake_curl):
 assert s["upload"](baseline,Path("test.tar"))["state"]=="uploaded"
print("Draft-only resumption guard, no credential argument, standard bearer format and approved upload URL passed.")
