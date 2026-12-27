# -*- coding: utf-8 -*-
"""中教网院 / 中国教育干部网络学院 刷课入口

用法
----
    python main.py                 # 按 config.txt 配置，刷完班级内所有未完成必修课
    python main.py --list          # 只列课程与进度，不上报
    python main.py --course 312103 # 只刷指定课程（可重复）
    python main.py --filter 政治理论 # 只刷备注/标题含关键字的课程
    python main.py --interval 28 --mins 5   # 调上报节奏（mins 上限 5）

登录策略：config.txt 里的 COOKIE 优先；校验失败自动用 USERNAME/PASSWORD 重登，
并把新 Cookie 回写 config.txt。
"""
import argparse
import os
import sys
import time
import traceback

from enaea import (EnaeaApi, EnaeaSession, LoginError, Settings, StudyEngine,
                   parse_circle_link)


def _fix_console_encoding():
    """Windows 控制台/管道混用时中文会乱码，这里统一成 UTF-8。"""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    except Exception:                        # noqa: BLE001
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            if (stream.encoding or "").lower().replace("-", "") != "utf8":
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:                    # noqa: BLE001
            pass


def build_parser():
    p = argparse.ArgumentParser(description="中教网院刷课")
    p.add_argument("--list", action="store_true", help="只列出课程进度")
    p.add_argument("--course", action="append", default=None,
                   help="只刷指定 courseId，可重复")
    p.add_argument("--courses-file", default=None,
                   help="从文件读 courseId 列表（逗号/换行分隔），配合凑学时方案使用")
    p.add_argument("--filter", default=None, help="按关键字过滤课程（备注或标题）")
    p.add_argument("--max", type=int, default=None, help="本次最多刷几门")
    p.add_argument("--interval", type=int, default=None, help="两次上报最小间隔秒数")
    p.add_argument("--mins", type=int, default=None, help="单次上报学时分，上限 5")
    p.add_argument("--target", type=float, default=None, help="目标进度百分比")
    p.add_argument("--login-only", action="store_true", help="只登录并保存 Cookie")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    cfg = Settings()

    link = cfg["COURSE_LINK"]
    circle_id, syllabus_id = parse_circle_link(link)
    if not circle_id or not syllabus_id:
        print("[!] config.txt 的 COURSE_LINK 里没有解析到 circleId / syllabusId")
        return 2

    print("== 中教网院刷课 ==")
    print("目标班级 circleId={} syllabusId={}".format(circle_id, syllabus_id))

    sess = EnaeaSession(cfg)
    try:
        method = sess.login()
    except LoginError as exc:
        print("[!] {}".format(exc))
        return 3
    print("登录方式：{}   用户：{}".format(
        "Cookie 复用" if method == "cookie" else "账号密码",
        sess.user_name or sess.account_id or "?"))

    if args.login_only:
        print("[√] Cookie 已写回 config.txt")
        return 0

    api = EnaeaApi(sess, circle_id)

    print("\n-- 拉取课程列表 --")
    try:
        courses = api.list_courses(syllabus_id)
    except Exception as exc:                  # noqa: BLE001
        print("[!] 课程列表拉取失败：{}".format(exc))
        traceback.print_exc()
        return 4
    print("共 {} 门课".format(len(courses)))

    # ---- 列表模式 ----
    if args.list:
        print()
        for c in courses:
            print(("  ✓ " if c.done else "  · ") + str(c))
        done = sum(1 for c in courses if c.done)
        print("\n已完成 {}/{}".format(done, len(courses)))
        return 0

    # ---- 过滤 ----
    key_filter = (args.filter if args.filter is not None else cfg["COURSE_FILTER"]).strip()
    todo = [c for c in courses if not c.done]
    wanted = set()
    if args.course:
        wanted.update(str(x) for x in args.course)
    if args.courses_file:
        with open(args.courses_file, "r", encoding="utf-8-sig") as f:
            for token in f.read().replace("\n", ",").split(","):
                token = token.strip()
                if token:
                    wanted.add(token)
    if wanted:
        todo = [c for c in todo if str(c.course_id) in wanted]
    if key_filter:
        keys = [k.strip() for k in key_filter.replace("，", ",").split(",") if k.strip()]
        todo = [c for c in todo if any(k in (c.remark + c.title) for k in keys)]
    limit = args.max if args.max is not None else cfg.get_int("MAX_COURSES", 0)
    if limit and limit > 0:
        todo = todo[:limit]

    if not todo:
        print("\n没有需要刷的课程（都已 100%）。")
        return 0

    print("\n本次待刷 {} 门：".format(len(todo)))
    for c in todo:
        print("  " + str(c))

    engine = StudyEngine(
        api, sess,
        interval=args.interval if args.interval is not None
        else cfg.get_int("LOG_INTERVAL", 28),
        minutes=args.mins if args.mins is not None
        else cfg.get_int("STUDY_MINS_PER_LOG", 5),
        target=args.target if args.target is not None
        else float(cfg.get_int("TARGET_PROGRESS", 100) or 100),
    )

    done_count = 0
    started = time.time()
    try:
        for idx, course in enumerate(todo, 1):
            print("\n[{}/{}]".format(idx, len(todo)))
            if engine.study_course(course):
                done_count += 1
        print("\n== 结束：{}/{} 门完成，用时 {}，上报 {} 次 ≈ {} 分钟学时，"
              "命中限流 {} 次、double {} 次、重登 {} 次、失败 {} 次 ==".format(
                  done_count, len(todo), _dur(time.time() - started),
                  engine.stats["logs"], engine.stats["minutes"],
                  engine.stats["frequent"], engine.stats["double"],
                  engine.stats["relogin"], engine.stats["failed"]))
    except KeyboardInterrupt:
        print("\n[!] 手动中断，已保存 Cookie")
    finally:
        try:
            cfg.save_cookies(sess.s)
        except Exception:                     # noqa: BLE001
            pass
    return 0


def _dur(sec):
    sec = int(sec)
    return "{} 分 {} 秒".format(sec // 60, sec % 60)


if __name__ == "__main__":
    _fix_console_encoding()
    sys.exit(main())
