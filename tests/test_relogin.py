# -*- coding: utf-8 -*-
"""回归测试：两条同名 ASUSS（已失效）+ 强制走密码重登，不应抛 CookieConflictError"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
from enaea import EnaeaSession, Settings  # noqa: E402

cfg = Settings()
# 构造"过期但同名重复"的 Cookie 现场：两条 ASUSS + 一条 study 域 JSESSIONID
dead = [
    {"name": "ASUSS", "value": "DEADTICKET_AAAAAAAAAAAAAAAAAAAA", "domain": ".enaea.edu.cn", "path": "/"},
    {"name": "ASUSS", "value": "DEADTICKET_BBBBBBBBBBBBBBBBBBBB", "domain": "study.enaea.edu.cn", "path": "/"},
    {"name": "JSESSIONID", "value": "DEADSESSION-n5.web76", "domain": "study.enaea.edu.cn", "path": "/"},
]
cfg.set("COOKIE", json.dumps(dead, ensure_ascii=False, separators=(",", ":")), persist=True)
print("1) 已写入 {} 条失效 Cookie（其中 ASUSS 重复 2 条）".format(len(dead)))

s = EnaeaSession(cfg)
method = s.login()
print("2) 登录方式 =", method, "（期望 password）")
assert method == "password", "应回退到账号密码"

back = json.loads(cfg["COOKIE"])
names = [(i["name"], i["domain"]) for i in back]
print("3) 回写 Cookie：{} 条，ASUSS {} 条".format(
    len(back), sum(1 for n, _ in names if n == "ASUSS")))
print("   ", names)
assert any(n == "ASUSS" and d == "study.enaea.edu.cn" for n, d in names), "study 域 ASUSS 缺失"
assert "DEADTICKET" not in cfg["COOKIE"], "失效票据未被替换"

print("4) 再次登录，应命中 Cookie 复用")
s2 = EnaeaSession(cfg)
print("   方式 =", s2.login(), "| 用户 =", s2.user_name)
print("[OK] 重复 ASUSS + 失效 Cookie 场景已修复")
