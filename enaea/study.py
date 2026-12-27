# -*- coding: utf-8 -*-
"""刷课引擎：单课件上报状态机。

实测结论（决定了这里的参数）
---------------------------
1. studyLog 每成功一次，服务端最多记 5 分钟学时（studyMins 传 50 也只加 5 分钟）。
2. 两次成功上报之间有约 25 秒冷却，期间返回 {"message":"request frequently!"}。
3. 上报前必须先调 statisticForCCVideo 做播放前置校验，否则返回 {"message":"double"}
   （页面提示"系统检测到您正在同时观看多门课程"）。
4. 进度 = 已计学时 / 课件总时长，到 100 封顶。

因此加速比 ≈ 5 分钟 / 28 秒 ≈ 10~12 倍：一门 30 分钟的课约 6 次上报、3 分钟搞定。
"""
import time

from .api import BASE, MAX_MINUTES_PER_LOG, classify, hhmmss_to_minutes


def now():
    return time.time()


def fmt(sec):
    sec = int(sec)
    return "{}:{:02d}".format(sec // 60, sec % 60)


class StudyEngine:
    def __init__(self, api, session, interval=28, minutes=MAX_MINUTES_PER_LOG,
                 target=100.0, verbose=True):
        self.api = api
        self.sess = session
        self.interval = max(6, int(interval))
        self.minutes = max(1, min(int(minutes), MAX_MINUTES_PER_LOG))
        self.target = float(target)
        self.verbose = verbose
        self.stats = {"logs": 0, "minutes": 0, "frequent": 0, "double": 0,
                      "relogin": 0, "failed": 0}

    # ---------------- 日志 ----------------
    def log(self, text):
        if self.verbose:
            print(text, flush=True)

    # ---------------- 单课件 ----------------
    def study_content(self, course, content):
        title = content.filename[:28] or str(content.content_id)
        total_min = hhmmss_to_minutes(content.length) or 30
        self.log("  ├ 课件 {} {} ({} 分钟)".format(content.content_id, title, total_min))

        ok, msg = self.api.preflight(course.course_id, content.content_id)
        if not ok:
            self.log("  │ ✗ 前置校验失败：{}".format(msg))
            return False

        last_log = 0.0
        errors = frequent = 0
        relogined = False

        while content.progress < self.target:
            # 冷却：服务端约 25 秒，低于它就 request frequently!
            wait = self.interval - (now() - last_log)
            if wait > 0:
                time.sleep(wait)

            ok, progress, msg = self.api.study_log(
                content.content_id, self.minutes, course_id=course.course_id)
            last_log = now()

            if ok:
                errors = frequent = 0
                self.stats["logs"] += 1
                self.stats["minutes"] += self.minutes
                if progress is not None:
                    content.progress = progress
                self.log("  │ +{} 分钟 -> {:5.1f}%".format(self.minutes, content.progress))
                continue

            kind = classify(msg)
            if kind == "frequent":
                # 冷却没到，等一会儿再来，不消耗重试次数
                frequent += 1
                self.stats["frequent"] += 1
                if frequent > 12:
                    self.log("  │ ✗ 持续限流，放弃该课件")
                    self.stats["failed"] += 1
                    return False
                self.log("  │ · 限流（冷却未到），4 秒后重试")
                time.sleep(4)
                continue

            if kind == "double":
                # 会话的"当前播放课件"没对齐，重新做一次前置校验
                self.stats["double"] += 1
                self.log("  │ · double（会话未对齐），重新前置校验")
                self.api.preflight(course.course_id, content.content_id)
                time.sleep(2)
                continue

            if kind == "nologin":
                if relogined:
                    self.log("  │ ✗ 重新登录后仍未通过，放弃")
                    self.stats["failed"] += 1
                    return False
                relogined = True
                self.stats["relogin"] += 1
                self.log("  │ · 会话失效，用账号密码重登")
                try:
                    self.sess.relogin()
                except Exception as exc:      # noqa: BLE001
                    self.log("  │ ✗ 重登失败：{}".format(exc))
                    self.stats["failed"] += 1
                    return False
                self.api.preflight(course.course_id, content.content_id)
                continue

            if kind == "noauth":
                self.log("  │ ✗ 无权限（{}），跳过".format(msg))
                self.stats["failed"] += 1
                return False

            errors += 1
            self.log("  │ ? 未知返回：{} （第 {} 次）".format(msg or "空", errors))
            if errors > 5:
                self.stats["failed"] += 1
                return False
            time.sleep(5 * errors)

        # 收尾：按页面逻辑补一个 finish 标记，失败无所谓
        try:
            time.sleep(1.5)
            ok, _, msg = self.api.study_log(content.content_id, 0, finish=True,
                                            course_id=course.course_id)
            self.log("  │ √ 完成 {}  finish={}".format(
                "{:.0f}%".format(content.progress), "已标记" if ok else "跳过"))
        except Exception:                     # noqa: BLE001
            self.log("  │ √ 完成 {:.0f}%".format(content.progress))
        return content.progress >= self.target

    # ---------------- 单课程 ----------------
    def study_course(self, course):
        self.log("\n▶ 课程 {} {}".format(course.course_id, course.title))
        try:
            contents = self.api.list_contents(course.course_id)
        except Exception as exc:              # noqa: BLE001
            self.log("  ✗ 取课件列表失败：{}".format(exc))
            self.stats["failed"] += 1
            return False
        if not contents:
            self.log("  ✗ 没有课件（可能是外链课或实景课），跳过")
            return False

        self.log("  共 {} 个课件".format(len(contents)))
        all_ok = True
        for content in contents:
            if content.done:
                self.log("  ├ 课件 {} 已 100%，跳过".format(content.content_id))
                continue
            if not self.study_content(course, content):
                all_ok = False

        # 复核课程整体进度（课程进度 = 各课件平均值）
        try:
            latest = self.api.list_contents(course.course_id)
            avg = sum(c.progress for c in latest) / len(latest)
            course.progress = avg
            self.log("  └ 课程当前进度 {:.1f}%".format(avg))
        except Exception:                     # noqa: BLE001
            pass
        return all_ok
