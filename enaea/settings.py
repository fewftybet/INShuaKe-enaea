# -*- coding: utf-8 -*-
"""配置读写：config.txt（账号 / 密码 / Cookie / 刷课参数）

Cookie 由脚本自动回写，格式为 JSON 数组，保留原始 domain/path，
下次启动优先用它登录，失效后自动回退到账号密码。
"""
import json
import os
import re

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "config.txt")

DEFAULTS = {
    "COURSE_LINK": "",
    "USERNAME": "",
    "PASSWORD": "",
    "COOKIE": "",
    "STUDY_MINS_PER_LOG": "5",
    "LOG_INTERVAL": "28",
    "TARGET_PROGRESS": "100",
    "COURSE_FILTER": "",
    "MAX_COURSES": "0",
}


class Settings:
    def __init__(self, path=CONFIG_PATH):
        self.path = path
        self._data = dict(DEFAULTS)
        self._raw_lines = []
        self.load()

    # ---------- 读 ----------
    def load(self):
        if not os.path.exists(self.path):
            # 首次运行：优先从模板复制，保留注释
            example = os.path.join(os.path.dirname(self.path), "config.example.txt")
            if os.path.exists(example):
                try:
                    import shutil
                    shutil.copyfile(example, self.path)
                except OSError:
                    self.save()
            else:
                self.save()
        with open(self.path, "r", encoding="utf-8-sig") as f:
            self._raw_lines = f.read().splitlines()
        for line in self._raw_lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip().upper()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if key in self._data:
                self._data[key] = value

    # ---------- 写 ----------
    def save(self):
        lines = []
        if os.path.exists(self.path):
            with open(self.path, "r", encoding="utf-8-sig") as f:
                lines = f.read().splitlines()

        def put(key, value):
            pattern = re.compile(r"^\s*" + key + r"\s*=", re.I)
            new_line = "{} = {}".format(key, value)
            for i, line in enumerate(lines):
                if pattern.match(line):
                    lines[i] = new_line
                    return
            lines.append(new_line)

        for key in DEFAULTS:
            put(key, self._data.get(key, ""))
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    # ---------- 取值 ----------
    def __getitem__(self, key):
        return self._data.get(key.upper(), "")

    def get_int(self, key, default=0):
        try:
            return int(str(self._data.get(key.upper(), "")).strip())
        except (TypeError, ValueError):
            return default

    def set(self, key, value, persist=True):
        self._data[key.upper()] = "" if value is None else str(value)
        if persist:
            self.save()

    # ---------- 目标页解析 ----------
    @property
    def circle_id(self):
        return self._query("circleId")

    @property
    def syllabus_id(self):
        return self._query("syllabusId")

    def _query(self, name):
        m = re.search(r"[?&]" + name + r"=([^&#]+)", self["COURSE_LINK"], re.I)
        return m.group(1) if m else ""

    # ---------- Cookie ----------
    def load_cookies(self, session):
        raw = self["COOKIE"].strip()
        if not raw:
            return 0
        try:
            items = json.loads(raw)
        except ValueError:
            return 0
        count = 0
        for item in items:
            try:
                session.cookies.set(item["name"], item["value"],
                                    domain=item.get("domain") or "study.enaea.edu.cn",
                                    path=item.get("path") or "/")
                count += 1
            except (KeyError, TypeError):
                continue
        return count

    def save_cookies(self, session):
        # SCFUCKP_<accountId>_<courseId>_course 是服务端种的"当前课程"标记，
        # 留着它下次上报会被判定 double，所以不持久化，交给 preflight 重新种。
        items = [{"name": c.name, "value": c.value, "domain": c.domain,
                  "path": c.path} for c in session.cookies
                 if not c.name.upper().startswith("SCFUCKP")]
        self.set("COOKIE", json.dumps(items, ensure_ascii=False,
                                     separators=(",", ":")), persist=True)
        return len(items)
