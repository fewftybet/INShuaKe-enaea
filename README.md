<div align="center">

# INShuaKe

### 中教网院 / 中国教育干部网络学院 · 课程学时上报工具

[![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![requests](https://img.shields.io/badge/dependency-requests%3E%3D2.31-2CA5E0?logo=python&logoColor=white)](requirements.txt)
[![Version](https://img.shields.io/badge/version-v1.0.1-2ea44f)](#更新日志)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-8250df)](#环境要求)
[![GitHub](https://img.shields.io/badge/GitHub-fewftybet%2FINShuaKe--enaea-181717?logo=github&logoColor=white)](https://github.com/fewftybet/INShuaKe-enaea)

纯 `requests` 协议级实现 · 不启动浏览器 · 不识别验证码 · 不等待视频播放

[快速开始](#快速开始) · [功能特性](#功能特性) · [工作原理](#工作原理) · [命令行参数](#命令行参数) · [常见问题](#常见问题)

</div>

---

> [!CAUTION]
> **免责声明**：本项目仅限个人学习、技术研究及本人在自身账号上的合规使用。**严禁用于代刷课程、收费代学、接单转售等非法商业用途，严禁以任何形式传播、分发或售卖本工具及其衍生版本。** 使用、修改或传播本项目所产生的一切后果均由使用者自行承担。完整条款见 [免责声明](#免责声明)。

## 项目简介

**INShuaKe** 是一个面向 `study.enaea.edu.cn` 培训班「课程学习」的纯协议化学时上报工具。它会复用或自动获取登录会话，拉取班级课程与课件列表，跳过已完成内容，再按平台接口规则上报视频课件学时。

项目不依赖浏览器自动化，只使用 Python 标准库与 `requests`。所有接口参数、请求头和异常状态处理都集中在 `enaea/` 包中，方便按平台变化调整。

> [!NOTE]
> 本工具只处理视频课件。外链课、实景课、考试、论文、研讨和问卷不在处理范围内。

| 项目 | 默认值 / 说明 |
|---|---|
| Python | 3.8+（开发与验证使用 3.11） |
| 第三方依赖 | `requests>=2.31.0` |
| 单次上报学时 | **5 分钟**（服务端硬上限） |
| 两次上报间隔 | **28 秒**（服务端冷却约 25 秒） |
| 加速估算 | 5 分钟 ÷ 28 秒 ≈ 10.7 倍 |
| 30 分钟课件 | 约 6 次上报，约 3 分钟（不含重试） |
| 账号并发 | 同一账号只运行一个进程 |
| 当前版本 | v1.0.1 |

## 功能特性

| 能力 | 说明 |
|---|---|
| Cookie 优先登录 | 配置中保存有效 Cookie 时直接复用，无需每次输入密码 |
| 账号密码回退 | Cookie 缺失、失效或损坏时自动回退到账号密码登录 |
| 自动续期 | 运行中收到 `nologin` 会清空会话、重新登录并重做前置校验 |
| Cookie 安全回写 | 保留 Cookie 的 `domain` 和 `path`，兼容跨子域 `ASUSS` 票据 |
| 协议级上报 | 直接调用 `statisticForCCVideo` 与 `studyLog.do`，不依赖播放器 |
| 限流与状态处理 | 自动处理 `request frequently!`、`double`、`nologin` 和 `没有权限` |
| 课程筛选 | 支持指定课程、课程 ID 文件、关键字过滤和最大课程数 |
| 进度可见 | `--list` 只展示课程进度，不上报；运行中逐课件打印百分比 |
| 外链课跳过 | 没有可上报课件的课程会被识别并跳过，不中断整个任务 |
| 学时核算 | 统计总时长、已学时长和可上报时长，生成最短凑学时课程清单 |
| Windows 友好 | 自动把控制台输入输出切换为 UTF-8，减少中文乱码 |
| 凭据隔离 | `config.txt` 已加入 `.gitignore`，不会被打包上传 |
| 回归保障 | 包含重复 `ASUSS` 与失效 Cookie 场景的重登测试 |

## 工作原理

### 登录与会话

```mermaid
flowchart TD
    A[启动 main.py] --> B{config.txt 中存在 COOKIE?}
    B -- 是 --> C[载入 Cookie 并访问 myOffice.do]
    C --> D{页面出现 isGuest: false?}
    D -- 是 --> E[Cookie 复用成功]
    D -- 否或请求异常 --> F[清空 Cookie jar]
    B -- 否 --> F
    F --> G[账号密码 MD5 登录 passport]
    G --> H[取 ASUSS 并写入两个域]
    H --> I[访问 myOffice.do 建立 study 会话]
    I --> J[回写新 COOKIE 到 config.txt]
```

登录成功后，`passport.enaea.edu.cn` 会下发 `ASUSS` 单点票据。脚本需要把它同时写入 `.enaea.edu.cn` 和 `study.enaea.edu.cn`，再访问 `myOffice.do` 让 study 域建立本地会话。页面中出现 `isGuest: false` 才算登录成功。

### 学时上报

```mermaid
flowchart TD
    A[读取课程列表] --> B[读取课件列表]
    B --> C[statisticForCCVideo 前置校验]
    C --> D[POST studyLog 上报 5 分钟]
    D -- success --> E{进度 ≥ 目标?}
    E -- 否 --> F[等待上报间隔] --> D
    E -- 是 --> G[finish=true 收尾]
    D -- request frequently --> F
    D -- double --> C
    D -- nologin --> H[清空会话并账号密码重登] --> C
    D -- 没有权限或持续异常 --> I[记录失败并跳过]
```

服务端存在三道约束，项目参数按实测结果设计：

| 闸门 | 典型返回 | 本项目处理 |
|---|---|---|
| 播放前置校验 | `double` | 每个课件先调用 `statisticForCCVideo`；命中 `double` 时重新 preflight 再试 |
| 频率限制 | `request frequently!` | 默认间隔 28 秒；命中后等待 4 秒重试，连续多次失败后放弃该课件 |
| 单次上报上限 | 只记录 5 分钟 | 引擎把单次学时限制在 1 至 5 分钟，默认 5 分钟 |

按默认参数计算，每 28 秒上报 5 分钟学时，理论加速约 **10.7 倍**。把间隔压到 25 秒以下只会持续触发限流，通常不会更快。

<details>
<summary><strong>核心接口一览（点击展开）</strong></summary>

| 步骤 | 方法 | 端点 | 说明 |
|---|---|---|---|
| 登录 | `GET` | `passport.enaea.edu.cn/login.do` | 参数包含 `ajax=true`、`j_username`、`j_password`（明文密码的 MD5）、`callback=cb`；必须携带 `Referer` |
| 课程列表 | `GET` | `study.enaea.edu.cn/circleIndex.do?action=getMyClass` | 使用 `start`、`length` 分页，不是 DataTables 的 `iDisplayStart` |
| 课件列表 | `GET` | `study.enaea.edu.cn/course.do?action=getCourseContentList` | 需要 `courseId` 与 `circleId`，返回课件进度、时长、文件名 |
| 前置校验 | `GET` | `study.enaea.edu.cn/course.do?action=statisticForCCVideo` | 需要 `courseId`、`coursecontentId`、`circleId` |
| 学时上报 | `POST` | `study.enaea.edu.cn/studyLog.do` | 表单包含 `id`、`circleId`、`finish`、`studyMins`、`ct` |

</details>

## 环境要求

- Python **3.8+**
- `requests >= 2.31.0`
- Windows、macOS 或 Linux
- 可以访问 `https://passport.enaea.edu.cn/` 与 `https://study.enaea.edu.cn/`
- 一个有效的培训班账号，以及课程学习列表页 URL

## 快速开始

### 1. 获取代码并安装依赖

```bash
git clone https://github.com/fewftybet/INShuaKe-enaea.git
cd INShuaKe-enaea
python -m pip install -r requirements.txt
```

可选：使用虚拟环境隔离依赖。

```powershell
# Windows PowerShell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### 2. 创建配置

```powershell
# Windows PowerShell
Copy-Item config.example.txt config.txt
```

```bash
# macOS / Linux
cp config.example.txt config.txt
```

首次运行且 `config.txt` 不存在时，脚本也会自动从 `config.example.txt` 复制一份。

编辑 `config.txt`，至少填写以下三项：

```ini
COURSE_LINK = https://study.enaea.edu.cn/circleIndexRedirect.do?action=toNewMyClass&type=course&circleId=你的班级ID&syllabusId=你的课程ID&isRequired=true&studentProgress=0
USERNAME = 你的手机号或账号
PASSWORD = 你的明文密码
COOKIE =
```

> [!IMPORTANT]
> `PASSWORD` 填**明文密码**，脚本会自行计算 MD5，不要填写 MD5 结果。`COOKIE` 留空即可，脚本登录成功后会自动回写，不要手动粘贴分号分隔的 Cookie 字符串。

### 3. 检查课程进度

```bash
python main.py --list
```

只读取并展示课程与进度，不上报学时。如果能看到课程列表，说明登录和课程拉取正常。

### 4. 先小范围验证

```bash
python main.py --max 2
```

确认输出中的 `+5 分钟 -> xx%`、限流重试、Cookie 回写等行为符合预期后，再运行完整任务：

```bash
python main.py
```

运行过程中按 `Ctrl+C` 可以中断，已写入服务端的进度不会丢失，Cookie 也会被保存。

> [!TIP]
> 建议先跑 `--max 2` 验证账号、班级链接和会话是否正常，再启动整批课程。同一账号不要同时开多个脚本或浏览器播放页。

## 配置说明

`config.txt` 使用 `KEY = VALUE` 格式，键名不区分大小写，以 `#` 开头的行为注释。

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `COURSE_LINK` | 空 | 浏览器地址栏中「课程学习」列表页的整条 URL，需包含数字形式的 `circleId` 与 `syllabusId` |
| `USERNAME` | 空 | 登录手机号或邮箱；Cookie 失效时用于自动重登 |
| `PASSWORD` | 空 | 登录密码明文；脚本提交前计算 MD5 |
| `COOKIE` | 空 | 由脚本自动序列化写入，保留 `name`、`value`、`domain`、`path`；首次留空 |
| `STUDY_MINS_PER_LOG` | `5` | 单次上报分钟数，服务端硬上限 5，脚本会自动限制在 1 至 5 |
| `LOG_INTERVAL` | `28` | 两次上报的最小间隔秒数；低于服务端约 25 秒的冷却窗口会触发限流 |
| `TARGET_PROGRESS` | `100` | 目标进度百分比，达到后停止上报该课件 |
| `COURSE_FILTER` | 空 | 按备注或标题过滤，多个关键字用英文/中文逗号分隔；留空表示全部课程 |
| `MAX_COURSES` | `0` | 本次最多处理的课程数，`0` 表示不限制 |

命令行参数会在本次运行中覆盖对应的配置值，但不会写回 `config.txt`（Cookie 除外）。

## 命令行参数

```text
python main.py [选项]
```

| 参数 | 说明 |
|---|---|
| `--list` | 只列出课程与进度，不上报 |
| `--course COURSE_ID` | 只处理指定 `courseId`，可重复传入多次 |
| `--courses-file FILE` | 从文件读取课程 ID，支持逗号或换行分隔；常用于凑学时清单 |
| `--filter KEYWORDS` | 按备注或标题关键字过滤，多个关键字用逗号分隔 |
| `--max N` | 本次最多处理 N 门课程 |
| `--interval SEC` | 两次上报之间的最小间隔秒数，本次运行生效 |
| `--mins N` | 单次上报分钟数，上限 5，本次运行生效 |
| `--target PERCENT` | 目标进度百分比，默认 100 |
| `--login-only` | 只登录并保存 Cookie，随后退出 |
| `-h`, `--help` | 显示帮助 |

### 常用示例

```bash
# 只查看进度
python main.py --list

# 只处理一门课程
python main.py --course 312103

# 按文件中的课程 ID 执行凑学时方案
python main.py --courses-file plan_1080_courses.txt

# 只处理包含指定关键字的课程，最多 3 门
python main.py --filter "16-人工智能" --max 3

# 只刷新登录 Cookie
python main.py --login-only

# 本次临时调慢上报节奏
python main.py --interval 30 --mins 5
```

> [!WARNING]
> `StudyEngine` 会把间隔下限限制为 6 秒，但默认的 28 秒已经接近实测最优值。不要依赖调低间隔来提速，否则大概率只会得到更多 `request frequently!`。

## 学时核算

`tools/check_hours.py` 可以读取班级全部课程，统计总时长、已学时长与可上报视频时长，并按「课程时长从短到长」挑出凑够要求的最短课程清单。

```bash
# 仅查看统计，默认按 1080 分钟核算
python tools/check_hours.py

# 指定考核要求，并把课程 ID 清单写入文件
python tools/check_hours.py --require 1080 --plan plan_1080_courses.txt

# 按生成的清单执行
python main.py --courses-file plan_1080_courses.txt
```

以下为项目文档中记录的示例班级快照，实际结果以运行输出为准：

| 项目 | 示例数值 |
|---|---|
| 必修课 | 78 门，总时长 2826 分 50 秒 |
| 其中外链课 | 17 门，共 264 分钟（不走 `studyLog`） |
| 可上报视频课 | 61 门，共 2562 分 50 秒 |
| 平台考核要求 | 1080 分钟 |
| 总时长 / 要求 | 2.62 倍 |
| 可上报时长 / 要求 | 2.37 倍 |
| 示例最短清单 | 41 门，约 965.5 分钟 |

脚本会跳过 `contentType != "video"` 的课程、没有课件的课程与接口异常的课程，然后按当前缺口累计，直到满足 `--require`。若已经达标，会直接提示无需继续并退出。

## 项目结构

```text
.
├── main.py                  # 入口：参数解析、登录、筛选课程、调用上报引擎
├── config.example.txt       # 配置模板（不含账号信息）
├── requirements.txt         # 唯一第三方依赖：requests
├── selftest_auth.py         # 联机自检：Cookie 优先 / 密码回退 / 自动回写
├── enaea/
│   ├── __init__.py          # 包导出
│   ├── settings.py          # config.txt 读写、Cookie JSON 序列化与恢复
│   ├── auth.py              # Cookie 优先会话、MD5 登录、ASUSS 跨域处理、自动重登
│   ├── api.py               # 课程列表、课件列表、前置校验、学时上报接口
│   └── study.py             # 单课件上报状态机、限流/重登/完成判定
├── tests/
│   └── test_relogin.py      # 回归：重复 ASUSS + 失效 Cookie 场景
├── tools/
│   ├── check_hours.py       # 学时核算与凑学时清单生成
│   └── pack.ps1             # 白名单打包与敏感信息扫描脚本
├── 使用说明.md               # 面向首次使用者的详细操作手册
├── .gitignore               # 忽略 __pycache__、config.txt、courses.db
└── README.md
```

运行时会额外生成或使用以下本地文件：

- `config.txt`：包含账号、密码和 Cookie，已列入 `.gitignore`，**不要提交**。
- `plan_1080_courses.txt`：由 `check_hours.py --plan` 生成的课程 ID 清单。
- `courses.db`：运行产物，已列入 `.gitignore`。

## 自检与回归测试

仓库中的自检脚本需要访问真实平台，并会读取/改写本地 `config.txt`，不属于离线单元测试。

```bash
# 语法与字节码检查（离线）
python -m compileall -q .

# 联机自检：验证 Cookie 优先、密码回退和 Cookie 回写
python selftest_auth.py

# 联机回归：构造两条同名 ASUSS + 失效 Cookie，验证自动重登
python tests/test_relogin.py
```

> [!CAUTION]
> `selftest_auth.py` 与 `tests/test_relogin.py` 都会清空并重写 `config.txt` 中的 `COOKIE`。执行前请确认当前配置有效，并保留一份本地备份；不要把测试输出、Cookie 或 `config.txt` 粘贴到 Issue 中。

测试脚本成功时会输出类似：

```text
[OK] Cookie 优先 / 密码回退 / 自动回写 全部正常
[OK] 重复 ASUSS + 失效 Cookie 场景已修复
```

## 常见问题

<details>
<summary><strong>Q1. 运行提示 CookieConflictError 或无法自动重登怎么办？</strong></summary>

这是 v1.0.0 的已知问题：`config.txt` 同时保存了 `.enaea.edu.cn` 与 `study.enaea.edu.cn` 两条同名 `ASUSS`，旧代码使用 `session.cookies.get("ASUSS")` 时会抛出 `CookieConflictError`。

请升级到 **v1.0.1 或更高版本**。新版本在重登前先清空 Cookie jar，并通过 `_cookie_value()` 安全取值，同时保留两条跨域 `ASUSS`。

</details>

<details>
<summary><strong>Q2. 为什么会出现大量 <code>double</code> 或一直限流？</strong></summary>

`double` 表示服务端认为同一账号正在同时观看多门课程；一直返回 `request frequently!` 表示上报间隔不足约 25 秒，或另一个客户端正占用同一会话。

请关闭浏览器中的课程播放页和其他脚本，只保留一个 `main.py` 进程，并保持默认 `LOG_INTERVAL=28`。脚本在收到 `double` 时会重新做前置校验，在限流时会等待后重试。

</details>

<details>
<summary><strong>Q3. 外链课 / 实景课为什么刷不了？</strong></summary>

脚本通过 `studyLog.do` 上报视频课件学时。`coursecontentType = external_link` 的课程没有可上报的站内视频课件，或实际播放发生在外部站点，因此会被识别为「没有课件」并跳过。

外链课、考试、论文、研讨和问卷都不在工具处理范围内。

</details>

<details>
<summary><strong>Q4. Cookie 多久失效？失效后需要手动处理吗？</strong></summary>

Cookie 有效期不固定，通常为数天到数周。失效时，只要 `USERNAME` 与 `PASSWORD` 仍然有效，脚本会自动用账号密码重登、回写新 Cookie，并继续当前任务。

如果看到 `登录方式：账号密码`，通常表示本次会话是从过期 Cookie 自动恢复的，属于正常现象；下次运行会重新显示 `Cookie 复用`。

</details>

<details>
<summary><strong>Q5. 中途断网、关机或按了 Ctrl+C 会怎样？</strong></summary>

服务端会保留已经成功的学时进度。重新运行 `python main.py` 时，已完成的课程与课件会自动跳过，未完成部分从服务端当前进度继续。

脚本在 `finally` 分支中保存 Cookie，因此正常中断或按 `Ctrl+C` 后，Cookie 通常已经写回 `config.txt`。

</details>

<details>
<summary><strong>Q6. 生成清单里的课程已经完成了，怎么重新算？</strong></summary>

重新运行 `tools/check_hours.py` 即可根据服务端最新进度重新生成方案：

```bash
python tools/check_hours.py --require 1080 --plan plan_1080_courses.txt
python main.py --courses-file plan_1080_courses.txt
```

`main.py` 执行时也会跳过已经 100% 的课程。

</details>

<details>
<summary><strong>Q7. 能刷新得更快吗？</strong></summary>

不能稳定更快。服务端对单次上报只记录最多 5 分钟，`studyMins` 传更大值也只按 5 分钟计；两次成功上报之间约有 25 秒冷却。默认的 28 秒间隔是实测较稳妥的取值。

</details>

## 免责声明

> [!CAUTION]
> **使用、复制、修改或传播本项目，即视为你已阅读、理解并同意以下全部条款；如不同意，请立即停止使用并删除本项目。**

1. **仅限个人合法使用**：本项目仅用于个人学习、技术研究以及本人在自身学习账号上的合规操作，不得用于任何违反法律法规、平台规则或侵害他人权益的行为。
2. **禁止代刷与非法商业用途**：严禁将本项目用于代刷课程、代学代考、付费刷课、批量接单、商业运营、转售服务、引流牟利，或任何形式的非法商业用途。本项目不鼓励、不支持也不授权任何代刷服务。
3. **禁止传播工具**：未经项目作者明确书面许可，不得以任何形式复制、转载、分发、发布、出租、出售、公开传播本工具及其源代码、衍生版本或修改版本，也不得将其打包进其他产品或服务。
4. **风险与后果自行承担**：使用者应自行确认并遵守所在平台规则及当地法律法规。因使用、修改、传播、分发或依赖本项目而产生的任何直接或间接后果，包括但不限于账号处罚、学时分无效、数据丢失、经济损失、纠纷或法律责任，**均由使用者自行承担，项目作者及贡献者不承担任何责任**。
5. **无任何担保**：本项目按“现状”提供，不保证可用性、准确性、稳定性或适用于特定目的；平台接口、规则与考核要求可能随时变化，作者没有义务提供更新、维护或技术支持。
6. **立即停止使用**：如你不同意上述任一条款，或无法确保自身使用行为合法合规，请立即停止使用本项目并删除全部相关文件；继续使用即视为你接受全部条款并自行承担一切后果。

## 注意事项

1. **保护 `config.txt`**：其中包含明文密码和 `ASUSS` 票据（等同登录态）。不要提交到 Git、上传到网盘或发送给他人；`.gitignore` 已忽略该文件。
2. **单账号单进程**：不要同时运行多个脚本或与浏览器播放页并行，否则容易触发 `double` 与限流。
3. **使用自己的账号**：不要批量操作他人账号，也不要将脚本用于未经许可的账号。
4. **操作真实账号需谨慎**：联机自检会重写 Cookie；第一次运行前建议备份 `config.txt`。
5. **平台接口可能变化**：若服务端更新导致返回码或字段变化，请根据实际响应调整 `enaea/api.py` 或 `enaea/study.py`，并在 Issue 中提供脱敏后的错误信息。
6. **不要泄露票据**：提交 Issue、日志或截图前，请移除 `ASUSS`、`JSESSIONID`、手机号、密码与 Cookie。

## 更新日志

### v1.0.1

- 修复 Cookie 过期后无法自动重登的问题：`CookieConflictError: There are multiple cookies with name, 'ASUSS'`。
- 重登前清空 Cookie jar，确保旧票据不会继续随请求发送。
- 新增安全取值 `_cookie_value()`，兼容 `.enaea.edu.cn` 与 `study.enaea.edu.cn` 两条同名 `ASUSS`。
- 新增回归测试 `tests/test_relogin.py`，覆盖「重复 ASUSS + 失效 Cookie」场景。
- 持久化 Cookie 时继续跳过 `SCFUCKP*` 当前课程标记，避免下次启动被判定为 `double`。

### v1.0.0

- 首个版本：协议级学时上报、Cookie 复用与自动回写、课程筛选、学时核算与最省时清单生成。

---

<div align="center">

**如果这个项目对你有帮助，欢迎点一个 Star ⭐**

</div>
