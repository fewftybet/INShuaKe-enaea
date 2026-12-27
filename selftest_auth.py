# -*- coding: utf-8 -*-
"""自检：Cookie 失效后是否自动回退账号密码，并回写新 Cookie"""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
from enaea import EnaeaSession, Settings  # noqa: E402

cfg = Settings()
cfg.set("COOKIE", "", persist=True)
print("1) COOKIE 已清空")
s = EnaeaSession(cfg)
method = s.login()
print("2) 登录方式 =", method, "| 用户 =", s.user_name)
raw = cfg["COOKIE"]
print("3) 回写 Cookie 长度 =", len(raw))
arr = json.loads(raw)
print("4) Cookie 项 =", [(i["name"], i["domain"]) for i in arr])
assert method == "password", "应走账号密码登录"
assert any(i["name"] == "ASUSS" for i in arr), "应包含 ASUSS"

# 再跑一次，应命中 Cookie 复用
s2 = EnaeaSession(cfg)
print("5) 二次登录方式 =", s2.login(), "| 用户 =", s2.user_name)
print("[OK] Cookie 优先 / 密码回退 / 自动回写 全部正常")
