# -*- coding: utf-8 -*-
"""登录与会话：Cookie 优先，失效后走账号密码（密码 MD5 后提交 passport）。
"""
import hashlib
import json
import re

import requests

PASSPORT = "https://passport.enaea.edu.cn/"
BASE = "https://study.enaea.edu.cn/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

IS_GUEST_FALSE = re.compile(r"isGuest\s*:\s*false")


class LoginError(RuntimeError):
    pass


class EnaeaSession:
    """带自动重登的会话封装。"""

    def __init__(self, settings, timeout=30):
        self.settings = settings
        self.timeout = timeout
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": UA,
            "Referer": BASE,
            "Origin": BASE.rstrip("/"),
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        self.username = settings["USERNAME"].strip()
        self.password = settings["PASSWORD"]
        self.account_id = None
        self.user_name = ""

    # ---------- 对外 ----------
    def login(self):
        """返回 'cookie' 或 'password'，表示本次用的是哪种登录方式。"""
        used = None
        if self.settings.load_cookies(self.s):
            try:
                if self.check_login():
                    used = "cookie"
            except Exception:                 # noqa: BLE001
                # Cookie 损坏/过期/网络抖动都退回账号密码，不让调用方看到异常
                used = None
        if used is None:
            self.login_by_password()
            used = "password"
        self.settings.save_cookies(self.s)
        return used

    def relogin(self):
        """会话掉线后重登（只能用账号密码）。"""
        self.s.cookies.clear()
        self.login_by_password()
        self.settings.save_cookies(self.s)

    def get(self, url, **kw):
        kw.setdefault("timeout", self.timeout)
        return self.s.get(url, **kw)

    def post(self, url, **kw):
        kw.setdefault("timeout", self.timeout)
        return self.s.post(url, **kw)

    def request_json(self, method, url, **kw):
        kw.setdefault("timeout", self.timeout)
        kw.setdefault("headers", {})["X-Requested-With"] = "XMLHttpRequest"
        r = self.s.request(method, url, **kw)
        text = (r.text or "").strip()
        if not text:
            return {}
        try:
            return r.json()
        except ValueError:
            # 个别接口会返回 JSONP 包裹
            m = re.match(r"^[\w$.]+\((.*)\)\s*;?$", text, re.S)
            if m:
                try:
                    return json.loads(m.group(1))
                except ValueError:
                    pass
            return {"_raw": text[:300]}

    # ---------- 内部 ----------
    def _cookie_value(self, name, prefer_domain=None):
        """安全取 cookie 值。

        requests 的 cookies.get() 遇到同名不同域的 cookie 会抛
        CookieConflictError（本项目会同时会话存 .enaea.edu.cn 和
        study.enaea.edu.cn 两条 ASUSS），所以这里自己遍历挑选。
        """
        matched = [c for c in self.s.cookies if c.name == name]
        if not matched:
            return None
        if prefer_domain:
            for c in matched:
                if c.domain == prefer_domain:
                    return c.value
        return matched[-1].value

    def check_login(self):
        """用 myOffice.do 页面里的 isGuest 判断登录态。"""
        try:
            r = self.get(BASE + "myOffice.do")
        except requests.RequestException:
            return False
        if r.status_code != 200:
            return False
        if IS_GUEST_FALSE.search(r.text):
            m = re.search(r"accountId\s*:\s*(\d+)", r.text)
            if m:
                self.account_id = m.group(1)
            m = re.search(r"username\s*:\s*'([^']+)'", r.text)
            if m:
                self.user_name = m.group(1)
            return True
        return False

    def login_by_password(self):
        if not self.username or not self.password:
            raise LoginError("config.txt 里 USERNAME / PASSWORD 为空，且 Cookie 不可用")
        # 关键：先清空 jar。
        # config.txt 里会持久化两条同名 ASUSS（.enaea.edu.cn 与 study.enaea.edu.cn），
        # 直接复用会导致 requests 的 cookies.get("ASUSS") 抛 CookieConflictError，
        # 而且过期的 Cookie 还会跟着请求发出去。这里从干净会话开始重登。
        self.s.cookies.clear()
        pwd_md5 = hashlib.md5(self.password.encode("utf-8")).hexdigest()
        data = {
            "ajax": "true",
            "j_username": self.username,
            "j_password": pwd_md5,
            "_acegi_security_remember_me": "true",
            "callback": "cb",
        }
        # passport 登录强制校验 Referer，缺了会返回 {"success":false,"message":"Referer is null "}
        r = self.get(PASSPORT + "login.do", params=data,
                     headers={"Referer": BASE})
        info = {}
        try:
            info = r.json()
        except ValueError:
            m = re.match(r"^[\w$.]+\((.*)\)\s*;?$", r.text.strip(), re.S)
            if m:
                info = json.loads(m.group(1))
        if str(info.get("sS")) != "0" or not info.get("success"):
            msg = info.get("alertMessage") or info.get("message") or r.text[:120]
            code = info.get("sS")
            hint = {
                "101": "用户名或密码错误",
                "107": "账号被冻结（连续输错 5 次，等 15 分钟）",
                "900": "账号已过期",
                "1": "请输入密码",
            }.get(str(code), "")
            raise LoginError("登录失败：{} {}".format(msg, hint).strip())

        self.account_id = str(info.get("uI") or "")
        asuss = self._cookie_value("ASUSS", prefer_domain="passport.enaea.edu.cn")
        if not asuss:
            raise LoginError("登录成功但未拿到 ASUSS 票据")
        # 票据要在两个域上都种一次，study 域才会建立本地会话
        for domain in (".enaea.edu.cn", "study.enaea.edu.cn"):
            self.s.cookies.set("ASUSS", asuss, domain=domain, path="/")
        self.get(BASE + "myOffice.do")
        if not self.check_login():
            raise LoginError("SSO 票据已拿到，但 study 域会话建立失败")
        return True
