# -*- coding: utf-8 -*-
"""学时核算：班级必修课总时长 vs 考核要求，并生成"最省时凑学时"方案

用法：
    python tools/check_hours.py                # 只看统计
    python tools/check_hours.py --require 1080 --plan plan_1080_courses.txt
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from enaea import (EnaeaApi, EnaeaSession, Settings,  # noqa: E402
                   parse_circle_link)

MIN_PER_REPORT = 5
REPORT_SEC = 28


def sec_of(text):
    parts = str(text or "").split(":")
    try:
        nums = [int(float(p)) for p in parts]
    except ValueError:
        return 0
    while len(nums) < 3:
        nums.insert(0, 0)
    return nums[-3] * 3600 + nums[-2] * 60 + nums[-1]


def fmt(sec):
    sec = int(round(sec))
    return "{} 分 {:02d} 秒".format(sec // 60, sec % 60)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--require", type=float, default=1080, help="考核要求分钟数")
    ap.add_argument("--plan", default="", help="把凑学时方案写入该文件")
    args = ap.parse_args()

    cfg = Settings()
    circle_id, syllabus_id = parse_circle_link(cfg["COURSE_LINK"])
    sess = EnaeaSession(cfg)
    print("登录方式:", sess.login(), "| 用户:", sess.user_name)
    api = EnaeaApi(sess, circle_id)
    courses = api.list_courses(syllabus_id)

    total = sum(sec_of(c.length) for c in courses)
    studied = sum(sec_of(c.length) * c.progress / 100 for c in courses)
    print("课程数 {}，总时长 {}（{:.1f} 分钟），已学 {:.1f} 分钟".format(
        len(courses), fmt(total), total / 60, studied / 60))

    print("\n{:<26}{:>4}{:>12}{:>12}".format("分组", "门", "总时长", "已学"))
    print("-" * 56)
    groups = {}
    for c in courses:
        g = c.remark or "未分组"
        a, b, n = groups.get(g, (0, 0, 0))
        groups[g] = (a + sec_of(c.length), b + sec_of(c.length) * c.progress / 100, n + 1)
    for g, (a, b, n) in groups.items():
        print("{:<26}{:>4}{:>12}{:>12}".format(g, n, fmt(a), fmt(b)))
    print("-" * 56)

    # 外链课识别
    links = [c for c in courses if c.content_type != "video"]
    link_sec = sum(sec_of(c.length) for c in links)
    playable = total - link_sec
    print("\n其中外链/非视频课 {} 门 {}（studyLog 刷不到），"
          "可刷视频课 {} 门 {}".format(
              len(links), fmt(link_sec), len(courses) - len(links), fmt(playable)))

    need_min = args.require - studied / 60
    print("\n=== {} 分钟核对 ===".format(int(args.require)))
    print("总时长 / 要求      : {:.2f} 倍".format(total / 60 / args.require))
    print("可刷时长 / 要求    : {:.2f} 倍".format(playable / 60 / args.require))
    print("还差               : {:.1f} 分钟".format(max(0, need_min)))
    print("结论               : 可刷时长{}要求".format(
        "≥" if playable / 60 >= args.require else "<"))
    if need_min <= 0:
        print("已经达标，无需再刷。")
        return 0

    # 最短优先凑学时，跳过没课件的（外链课）
    undone = sorted([c for c in courses if c.progress < 100], key=lambda c: sec_of(c.length))
    acc, picked, bad = 0.0, [], []
    for c in undone:
        if acc >= need_min:
            break
        if c.content_type != "video":
            bad.append((c, "外链课"))
            continue
        try:
            contents = api.list_contents(c.course_id)
        except Exception as exc:              # noqa: BLE001
            bad.append((c, "接口异常 {}".format(exc)))
            continue
        if not contents:
            bad.append((c, "无课件"))
            continue
        picked.append((c, sec_of(c.length) / 60))
        acc += sec_of(c.length) / 60

    reports = sum(int(-(-m // MIN_PER_REPORT)) for _, m in picked)
    print("\n=== 最省时方案：{} 门，{} 分钟 ===".format(len(picked), round(acc, 1)))
    print("跳过 {} 门不可刷（外链/无课件）".format(len(bad)))
    for c, m in picked:
        print("  {:>8} {:>6.1f} 分钟  {}".format(c.course_id, m, c.title[:34]))
    print("\n约 {} 次上报 × {} 秒 ≈ {} 分钟挂机，"
          "完成后学时约 {:.0f} 分钟".format(
              reports, REPORT_SEC, round(reports * REPORT_SEC / 60),
              studied / 60 + acc))

    if args.plan:
        with open(args.plan, "w", encoding="utf-8") as f:
            f.write(",".join(str(c.course_id) for c, _ in picked) + "\n")
        print("课程 ID 已写入 {}，用 main.py --courses-file {} 执行".format(
            args.plan, args.plan))
    return 0


if __name__ == "__main__":
    sys.exit(main())
