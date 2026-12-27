# -*- coding: utf-8 -*-
"""study.enaea.edu.cn 业务接口封装（已实测）

接口清单
--------
GET  circleIndex.do?action=getMyClass      班级下课程列表（分页参数是 start / length，不是 iDisplayStart）
GET  course.do?action=getCourseContentList 某门课的课件列表（含每个课件进度、时长）
GET  course.do?action=statisticForCCVideo  播放前置校验（必须先调，否则 studyLog 返回 double）
POST studyLog.do                           学时上报：id / circleId / finish / studyMins / ct
"""
import re

BASE = "https://study.enaea.edu.cn/"

DONE_PROGRESS = 100
MAX_MINUTES_PER_LOG = 5      # 服务端单次最多计 5 分钟（实测 studyMins=50 只加 5 分钟）

MSG_FREQUENT = "request frequently"
MSG_DOUBLE = "double"
MSG_NOLOGIN = "nologin"
MSG_NO_AUTH = "没有权限"


class Course:
    __slots__ = ("course_id", "title", "progress", "remark", "length",
                 "content_type", "teacher")

    def __init__(self, dto, item):
        self.course_id = dto.get("courseId")
        self.title = (dto.get("courseTitle") or dto.get("redCourseTitle") or "").strip()
        try:
            self.progress = float(str(dto.get("studyProgress") or 0))
        except ValueError:
            self.progress = 0.0
        self.remark = item.get("remark") or ""
        self.length = dto.get("contentLength") or ""
        self.content_type = dto.get("coursecontentType") or ""
        self.teacher = item.get("teacherName") or ""

    @property
    def done(self):
        return self.progress >= DONE_PROGRESS

    def __str__(self):
        return "[{}] {:>5.1f}%  {:>8}  {}  {}".format(
            self.course_id, self.progress, self.length, self.remark, self.title)


class Content:
    __slots__ = ("content_id", "filename", "progress", "length")

    def __init__(self, raw):
        self.content_id = raw.get("id")
        self.filename = (raw.get("filename") or raw.get("courseContentStr") or "").strip()
        try:
            self.progress = float(str(raw.get("studyProgress") or 0))
        except ValueError:
            self.progress = 0.0
        self.length = raw.get("length") or ""

    @property
    def done(self):
        return self.progress >= DONE_PROGRESS

    @property
    def pipelined(self):
        """音视频类课件才走 studyLog 上报。"""
        return True

    def __str__(self):
        return "[{}] {:>5.1f}%  {:>8}  {}".format(
            self.content_id, self.progress, self.length, self.filename)


def hhmmss_to_minutes(text):
    """'00:30:05' -> 30"""
    if not text:
        return 0
    parts = str(text).split(":")
    try:
        nums = [int(float(p)) for p in parts]
    except ValueError:
        return 0
    while len(nums) < 3:
        nums.insert(0, 0)
    h, m, s = nums[-3], nums[-2], nums[-1]
    return int(h * 60 + m + (1 if s >= 30 else 0))


class EnaeaApi:
    PAGE_SIZE = 20

    def __init__(self, session, circle_id):
        self.sess = session
        self.circle_id = str(circle_id)

    # ---------------- 课程列表 ----------------
    def list_courses(self, syllabus_id, page_limit=50):
        out, start = [], 0
        while True:
            data = self.sess.request_json(
                "GET", BASE + "circleIndex.do",
                params={
                    "action": "getMyClass",
                    "circleId": self.circle_id,
                    "syllabusId": str(syllabus_id),
                    "categoryRemark": "all",
                    "isCompleted": "",
                    "start": str(start),
                    "length": str(self.PAGE_SIZE),
                    "sEcho": "1",
                })
            lst = (data.get("result") or {}).get("list") or []
            for item in lst:
                dto = item.get("studyCenterDTO") or {}
                if dto.get("courseId"):
                    out.append(Course(dto, item))
            start += self.PAGE_SIZE
            total = data.get("totalCount") or 0
            if len(lst) < self.PAGE_SIZE or start >= total or start >= page_limit * self.PAGE_SIZE:
                break
        return out

    # ---------------- 课件列表 ----------------
    def list_contents(self, course_id):
        data = self.sess.request_json(
            "GET", BASE + "course.do",
            params={"action": "getCourseContentList", "courseId": str(course_id),
                    "circleId": self.circle_id})
        lst = (data.get("result") or {}).get("list") or []
        return [Content(it) for it in lst if it.get("id")]

    # ---------------- 播放前置校验 ----------------
    def preflight(self, course_id, content_id):
        data = self.sess.request_json(
            "GET", BASE + "course.do",
            params={"action": "statisticForCCVideo", "courseId": str(course_id),
                    "coursecontentId": str(content_id),
                    "circleId": self.circle_id},
            headers={"Referer": BASE + "viewerforccvideo.do?courseId={}&circleId={}".format(
                course_id, self.circle_id)})
        return bool(data.get("success")), (data.get("message") or "")

    # ---------------- 学时上报 ----------------
    def study_log(self, content_id, minutes, finish=False, course_id=None):
        import time
        data = self.sess.request_json(
            "POST", BASE + "studyLog.do",
            data={"id": str(content_id), "circleId": self.circle_id,
                  "finish": "true" if finish else "false",
                  "studyMins": str(int(minutes)),
                  "ct": str(int(time.time() * 1000))},
            headers={"Referer": BASE + "viewerforccvideo.do?courseId={}&circleId={}".format(
                course_id or "", self.circle_id)})
        ok = bool(data.get("success"))
        msg = str(data.get("message") or "").lower()
        progress = data.get("progress")
        try:
            progress = float(progress)
        except (TypeError, ValueError):
            progress = None
        return ok, progress, msg


def classify(msg):
    """把服务端返回的 message 归类，交给上层决定怎么处理。"""
    msg = (msg or "").lower()
    if MSG_FREQUENT in msg:
        return "frequent"
    if msg == MSG_DOUBLE or MSG_DOUBLE in msg:
        return "double"
    if MSG_NOLOGIN in msg:
        return "nologin"
    if MSG_NO_AUTH in msg:
        return "noauth"
    return "other"


def parse_circle_link(link):
    """从班级页面 URL 里取 circleId / syllabusId。"""
    circle = re.search(r"[?&]circleId=(\d+)", link or "", re.I)
    syllabus = re.search(r"[?&]syllabusId=(\d+)", link or "", re.I)
    return (circle.group(1) if circle else "",
            syllabus.group(1) if syllabus else "")
