#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Describe Lizahar's own settings instead of writing unrelated Azahar options."""
import argparse
import json

def main():
    p = argparse.ArgumentParser()
    p.add_argument("action")
    p.add_argument("--system", required=True, choices=("n3ds",))
    p.add_argument("--data", required=True)
    p.add_argument("--game")
    p.add_argument("--key")
    p.add_argument("--value")
    p.add_argument("--edits")
    a = p.parse_args()
    name = "Lizahar3DSEN"
    help_text = "게임 실행 중 기기의 메뉴 버튼을 눌러 Lizahar3DSEN 설정을 여세요."
    if a.action != "view":
        print(json.dumps({"ok": False, "name": name, "error": help_text}, ensure_ascii=False))
        return 64
    print(json.dumps({
        "ok": True, "name": name, "modified": 0,
        "options": [{"key": "lizahar_menu", "label": "Lizahar3DSEN 설정 위치", "help": help_text,
                     "category": "screen", "base": "menu", "current": "menu", "own": False,
                     "locked": True, "values": [["menu", "게임 실행 중 메뉴 버튼"]]}],
    }, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
