# 图书馆抢座助手（traceint）

> 针对使用「我去图书馆」（traceint.com）SaaS 的高校图书馆，提供自助抢座与空座监控。

## 特性

- **凭证自持**：用户用自己的微信账号，系统不代持、不共享
- **多任务**：多个自习室按优先级排队，每个自习室可设多个志愿座位
- **智能选座**：空座充足时严格按志愿挑；空座稀少时"有哪个抢哪个"
- **两种模式**：`reserve` 自动占座 / `notify` 只提醒不提交
- **全链路日志**：每次执行的轮询、选座、提交过程都可追溯
- **邮件通知**：抢座成功/失败、凭证即将过期、触发验证码
- **管理面板**：用户管理、任务监控、凭证健康度、审计日志
- **一键部署**：Docker Compose，两条命令跑起来

## 快速开始

```bash
git clone <你的仓库地址>
cd seatgrab

cp .env.example .env
# 编辑 .env，至少修改 JWT_SECRET / ADMIN_PASSWORD / SMTP_*

docker compose up -d
```

访问 `http://127.0.0.1:8081`（端口见 `.env` 的 `WEB_PORT`）。

| 项 | 默认值 |
|---|---|
| Web 面板 | http://127.0.0.1:8081 |
| API 文档 | http://127.0.0.1:8081/api/docs |
| 管理员账号 | `.env` 的 `ADMIN_USERNAME` / `ADMIN_PASSWORD` |
| 注册邀请码 | `.env` 的 `INVITE_CODES`，留空则任何人可注册 |

```bash
./start.bat                      # Windows 启动
./stop.bat                       # Windows 停止
docker compose logs -f backend   # 查看日志
```

## 使用前必读

**本项目不包含任何自动化操作微信客户端的代码，这是有意的设计。**

微信客户端会检测 UI 自动化与中间人抓包，触发「使用外挂或非官方客户端」警告，
严重时封号。而多数学校**一个学号只能绑定一个微信，解绑后一年内不能重新绑定**，
账号一旦出问题代价极大。

因此凭证由**你在正常使用微信时自行获取**（手动粘贴 Cookie），
系统只在服务端用标准 HTTP 请求完成抢座。详见第 3 章。

## 环境备注

- **Docker 镜像源**：国内访问 Docker Hub 需配置镜像源，在 `~/.docker/daemon.json` 加：

  ```json
  { "registry-mirrors": ["https://docker.m.daocloud.io", "https://docker.1ms.run"] }
  ```

- **PyPI**：建议清华源 `https://pypi.tuna.tsinghua.edu.cn/simple`
  （ddddocr 的 wheel 有 75MB，部分镜像会下载损坏导致 hash 校验失败）
- **npm**：建议 `https://registry.npmmirror.com`

---

## 1. 项目目标

为校内同学提供自动抢座服务：用户在自己的账号下配置「想去的自习室 + 偏好座位 + 时间段」，
系统在该时段内自动轮询空座，发现即提交预约，并通过通知渠道告知结果。

部署在自有服务器上，提供**用户端**与**管理员面板**两套界面。

---

## 2. 已验证的技术事实

### 2.1 目标系统

| 项 | 值 |
|---|---|
| 平台 | 「我去图书馆」SaaS（traceint.com），非学校自研 |
| 学校 | `<你的学校名>`，`schId = <你的 schId>` |
| 微信 appid | `<微信 appid>`，OAuth scope = `snsapi_userinfo` |
| 抢座页 | `https://web.traceint.com/web/index.html`（uni-app SPA，hash 路由） |
| 认证中间页 | `https://wechat.v2.traceint.com/index.php/urlNew/auth.html` |

### 2.2 API 形态：GraphQL

```
POST https://wechat.v2.traceint.com/index.php/graphql/
Content-Type: application/json
Cookie: <完整 Cookie>
User-Agent: <微信内置浏览器 UA>
X-Requested-With: com.tencent.mm

{"query": "...", "variables": {...}}
```

- 服务端 **禁用了 introspection**，schema 需从前端 JS 逆向（已完成，81 个操作）
- 根字段统一为 `userAuth { ... }`
- 失败返回 `{"errors":[{"msg":"<中文>","code":N}], "data":{...:null}}`

### 2.3 认证机制

- 登录态是 **JWT，存放在 Cookie 的 `Authorization` 字段**（不是请求头）
- JWT 载荷：`{"userId":<用户ID>,"schId":<学校ID>,"expireAt":<unix>,"tag":"cookie-xxxx"}`
- Cookie 组成：`Authorization`(JWT) / `wechatSESS_ID` / `FROM_TYPE` / `v` / `HMACCOUNT` / `FROM_CODE` / `SERVERID`
- **时效：`wechatSESS_ID` 1 小时，JWT 约 1.85 小时**
- `wechatSESS_ID` 的 domain 是 `.traceint.com`，**无 Secure 标志**（所以可用明文 HTTP 抓包）

> ⚠️ **Cookie 分隔符**：PC 微信内置浏览器发的是**逗号分隔**，服务端只认**分号分隔**，
> 直接粘贴逗号格式会返回 `Access Denied`。本项目已在 `credential_service.normalize_cookie()`
> 自动处理，两种格式都能用。

### 2.4 座位图与抢座

| 字段 | 含义 |
|---|---|
| `key` | **`"y,x"` 格式，y 在前**（如 `"7,3"` 表示 y=7, x=3） |
| `type` | `1` = 真座位；`2/3/6/7/8` = 桌子/墙/柱子等装饰 |
| `name` | 座位号（如 `"389"`） |
| `status` | `true` = 可点击的真座位 |
| `seat_status` | `0` 空闲 / `2` 预约中 / `3` 使用中 / `4` 不可用 / `5` 暂离 |

**可抢判定：`type == 1 && status == true && seat_status == 0`**

抢座 mutation（注意官方拼写少一个 e）：

```graphql
mutation reserueSeat($libId: Int!, $seatKey: String!, $captchaCode: String, $captcha: String!) {
  userAuth { reserve {
    reserueSeat(libId: $libId, seatKey: $seatKey,
                captchaCode: $captchaCode, captcha: $captcha)
  } }
}
```

> `reserveSeat`（正确拼写那个）是**废弃变体**，调用返回「请重新尝试」。必须用 `reserueSeat`。

**验证码只在服务端返回 `code == 1000` 时才触发**（风控），正常调用首次传空字符串即可。实测未触发。

### 2.5 关键操作清单

| 操作 | 类型 | 用途 |
|---|---|---|
| `getCurrentUser` | query | 用户信息（学号/学校/拉黑状态） |
| `list` | query | 全部自习室 + 实时座位统计 |
| `libLayout` | query | 指定自习室的座位图（含 seatKey） |
| `reserve` | query | 当前预约状态 |
| `reserueSeat` | mutation | **抢座** |
| `reserveCancle` | mutation | 取消预约（需 `sToken`） |
| `seatStatus` | query | 按座位号查状态 |
| `recordSettingSeat` | mutation | 设置常用座位 |
| `getUserConfig` | query | 用户配置 |

**已确认不可用**：`prereserve` 系列（`autoReserve`/`getStep`/`setStep1`）官方未对本校开放，
服务端返回「客户端程序版本太旧」。**不依赖此功能。**

### 2.6 认证通道结论

**没有非微信登录通道。** 81 个 GraphQL 操作中不存在 login / password / sms / token / refresh；
REST 侧 `/user/login`、`/api/login` 等均为 ThinkPHP 空路由（200 空响应）。

认证必须走微信 OAuth，而 `code` 只能由微信客户端产生 —— **这是整个系统的核心约束**。

---

## 3. 核心难点：凭证生命周期

```
凭证有效期 1~1.85 小时  <<  需要长期无人值守运行
```

### 3.1 唯一推荐方案：用户手动获取凭证

**结论先行：不要用脚本操作微信客户端。**

本项目不提供任何"自动抓包"方案，原因如下：

- traceint 的登录**只有微信 OAuth 一条路**，`code` 只能由微信客户端产生，服务端无法代劳
- 微信客户端有反自动化检测。用模拟器 / UI 自动化 / 中间人抓包操作微信，
  会触发「使用外挂或非官方客户端」警告，严重时封号
- 部分学校**一个学号只能绑定一个微信，解绑后一年内不能重新绑定** ——
  账号一旦出事，代价极大

**因此凭证由用户在正常使用微信时自行获取：**

```
用户在微信里正常打开选座页（纯人工操作）
        ↓
用抓包工具复制请求头中的 Cookie（约 30 秒）
        ↓
粘贴到本站「凭证绑定」页，系统自动校验并保存
        ↓
服务端用该 Cookie 调 GraphQL 接口完成抢座
```

**这条边界的意义**：
- 微信客户端侧**没有任何异常行为**（用户就是在正常用微信）
- 系统只在服务端发标准 HTTP 请求，与普通网页请求无本质差异
- 抢座只在固定时段发生 1~2 次，频率可控

### 3.2 凭证时效与应对

凭证有效期 **1~1.85 小时**，无法续期（不存在 refresh 机制）。实际使用建议：

| 做法 | 说明 |
|---|---|
| 抢座前 30 分钟获取 | 例如 6:00 抢座，5:30 获取凭证 |
| 设提醒 | 系统可在凭证剩余 < 15 分钟时邮件提醒 |
| 多用户各自维护 | 每个用户用自己的微信，互不影响 |

### 3.3 如何手工获取 Cookie

1. 手机安装抓包工具（Reqable / Stream / HttpCanary），或 PC 上用 Fiddler / Charles
2. 工具内安装并信任根证书
3. 手机设置代理指向抓包工具
4. 在微信里正常打开「座位预约」页面
5. 找到发往 `wechat.v2.traceint.com` 的请求，复制请求头的 `Cookie` 整串
6. 粘贴到本站「凭证绑定」页即可（**逗号或分号分隔都支持，系统会自动规范化**）

> ⚠️ 抓包工具用完记得关代理、卸载证书。

### 3.4 多用户扩展

每个用户绑定自己的凭证，互不共享。系统按 `user_id` 隔离任务与凭证，
不存在"一台设备服务多个账号"的隐患。

---

## 4. 系统架构

```
                    ┌──────────────┐
   浏览器 ─────────►│  Web (前端)   │
                    │  Vue3/React  │
                    └──────┬───────┘
                           │ REST / WebSocket
                    ┌──────▼───────┐
                    │  API 服务     │  FastAPI
                    │  - 用户认证   │  JWT
                    │  - 任务管理   │
                    │  - 凭证管理   │
                    └──────┬───────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
        ┌─────▼─────┐ ┌────▼─────┐ ┌────▼──────┐
        │ PostgreSQL│ │ 抢座引擎  │ │ 通知服务   │
        │           │ │ (Worker) │ │ 企业微信   │
        └───────────┘ └────┬─────┘ │ Server酱  │
                           │       │ Bark/邮件 │
                           │       └───────────┘
                    ┌──────▼───────┐
                    │ traceint API │
                    └──────────────┘
                           ▲
                    ┌──────┴───────┐
                    │ 凭证采集器    │
                    │ (模拟器)      │
                    └──────────────┘
```

### 技术选型建议

| 组件 | 选型 | 理由 |
|---|---|---|
| 后端 | Python 3.11 + FastAPI | 与抢座脚本、ddddocr 同语言，便于复用 |
| 数据库 | PostgreSQL（SQLite 起步） | 凭证、任务、日志需要事务 |
| 抢座引擎 | asyncio + httpx | 高并发轮询需要异步 |
| 定时调度 | APScheduler 或 Celery Beat | 任务生命周期管理 |
| 前端 | Vue3 + Vite + Element Plus | 管理面板生态成熟 |
| 验证码 | ddddocr | 离线、CPU 可跑、免费 |
| 通知 | 企业微信机器人 / Server酱 / Bark | 按用户偏好可选 |

---

## 5. 页面设计

### 5.1 用户端

#### （1）登录 / 注册页

- 手机号 + 密码注册登录（**本系统自己的账号体系**，与图书馆账号无关）
- 邀请码校验（防止校外人员注册）

#### （2）凭证绑定页 ⚠️ 核心页面

```
┌────────────────────────────────────────────────────┐
│  绑定图书馆账号                                      │
│                                                    │
│  状态：● 已绑定   学号 20240001   某某大学            │
│        凭证剩余 47 分钟   [立即刷新]                │
│                                                    │
│  ── 自动绑定（推荐）────────────────────────────    │
│  1. 打开微信，扫描下方二维码                         │
│     ┌──────────┐                                   │
│     │ 绑定码    │   绑定码：8F3K-29AX               │
│     │  二维码   │   有效期 10 分钟                  │
│     └──────────┘                                   │
│  2. 在微信内点击「允许」完成授权                     │
│  3. 系统自动获取凭证，显示上方状态                   │
│                                                    │
│  ── 手动上传（兜底）────────────────────────────    │
│  [ 粘贴 Cookie ]                        [提交]      │
│  查看抓包教程 ›                                     │
│                                                    │
│  ⚠️ 凭证约 1 小时过期，到期前会自动提醒              │
└────────────────────────────────────────────────────┘
```

- **自动绑定流程**：用户扫码 → 跳转到本系统的微信授权引导页 →
  引导页通过绑定码关联用户 → 触发凭证采集器为该用户采集 → 写回凭证池
- 凭证健康状态实时展示，剩余 < 15 分钟时高亮告警
- 凭证失效时：任务自动暂停 + 推送通知

#### （3）抢座任务配置页

```
┌────────────────────────────────────────────────────┐
│  新建抢座任务                                        │
│                                                    │
│  任务名称  [ 早八抢座 ]                              │
│                                                    │
│  目标自习室（可多选，按优先级排序）                   │
│  ┌──────────────────────────────────────────────┐  │
│  │ 1. 二楼 212自习室    400座   [×]   ↑↓         │  │
│  │ 2. 三楼 325自习室    400座   [×]   ↑↓         │  │
│  │ 3. 五楼 515自习室    400座   [×]   ↑↓         │  │
│  │ [+ 添加自习室]  （从实时列表中选择）             │  │
│  └──────────────────────────────────────────────┘  │
│                                                    │
│  偏好座位（可选，留空则任意空座）                    │
│  座位号  [ 389 ] [ 390 ] [+ 添加]                   │
│  或坐标  [ 7,3 ] [ 7,4 ]                            │
│                                                    │
│  执行时段                                            │
│  开始  [ 05:59:30 ]   结束  [ 06:10:00 ]            │
│  提前量 [ 500 ] ms    轮询间隔 [ 300 ] ms           │
│                                                    │
│  重复  [● 每天]  [○ 工作日]  [○ 仅一次]             │
│                                                    │
│  失败重试  [✓] 最多 [ 5 ] 次                        │
│  成功后是否停止  [✓]                                │
│                                                    │
│                    [保存并启用]                      │
└────────────────────────────────────────────────────┘
```

**自习室选择器**：调用 `list` 接口实时拉取，展示当前空座数，标注是否开放。

#### （4）我的任务 / 预约状态页

- 任务列表：名称、状态（运行中/已暂停/已完成）、下次执行时间
- 当前预约卡片：自习室、座位号、预约时间、保留倒计时
- 操作：暂停 / 启用 / 删除 / 立即执行一次
- 执行日志：每次尝试的详细记录

#### （5）通知设置页

- 渠道选择：企业微信机器人 / Server酱 / Bark / 邮件
- 事件勾选：预约成功 / 预约失败 / 凭证即将过期 / 凭证已失效
- 测试发送按钮

#### （6）个人中心

- 修改密码、查看绑定状态、注销

### 5.2 管理员面板

#### （1）总览 Dashboard

- 在线用户数 / 活跃任务数 / 今日成功抢座数
- 凭证健康度：正常 / 即将过期 / 已失效 的数量分布
- 采集器状态：模拟器在线情况、最近一次采集时间、成功率

#### （2）用户管理

- 用户列表：手机号、绑定学号、凭证状态、任务数、注册时间
- 操作：禁用 / 启用 / 重置凭证 / 查看日志

#### （3）任务监控

- 全局任务列表 + 实时状态
- 引擎负载：当前并发轮询数、QPS
- 异常任务高亮（连续失败、触发验证码）

#### （4）采集器管理 ⚠️

- 模拟器实例列表：在线状态、微信登录状态、绑定用户
- 手动触发采集 / 重启模拟器 / 重新登录微信
- 采集日志与失败原因

#### （5）系统配置

- 全局轮询频率上限（防止打爆 traceint 服务器）
- 并发任务上限
- 验证码策略
- 通知渠道全局配置

#### （6）审计日志

- 抢座记录、凭证变更、管理操作

---

## 6. 抢座引擎设计

### 6.1 单任务执行流程

```
定时触发（提前 lead_ms 到达）
   │
   ├─ 1. 前置检查
   │    ├─ 凭证是否有效（getCurrentUser 探活）
   │    ├─ 是否已有预约（query reserve）→ 有则跳过
   │    └─ 账号是否被拉黑（user_deny）
   │
   ├─ 2. 按优先级遍历目标自习室
   │    ├─ query libLayout(libId)
   │    ├─ 过滤：type==1 && status==true && seat_status==0
   │    ├─ 无空座 → 下一个自习室
   │    └─ 有空座 → 按偏好选座（座位号 → 坐标 → 随机）
   │
   ├─ 3. 提交 mutation reserueSeat
   │    ├─ 成功 → 记录 + 通知 + 结束
   │    ├─ code==1000（要验证码）→ 走验证码流程
   │    └─ 其他错误 → 记录 + 重试
   │
   └─ 4. 等待 poll_interval_ms 后继续，直到超时或成功
```

### 6.2 时钟对齐

traceint 的 `open_time` 是 Unix 时间戳，服务器时间与本地可能存在偏差。

- 用 HTTP 响应头 `Date` 计算偏移量 `offset = server_time - local_time`
- 轮询触发统一使用 `local_time + offset`

### 6.3 并发与限流

- 单用户单任务：串行轮询，不并发提交
- 全局：限制同时运行的任务数（建议 ≤ 10）
- 全局 QPS 上限：建议 ≤ 20 req/s，**避免打爆 traceint 服务器导致全校被限流**

### 6.4 幂等

- 每次执行前 `query reserve`，已有预约则直接跳过
- 提交成功后立即停止该任务

---

## 7. 验证码处理

### 7.1 现状

- `reserueSeat` 首次调用传空 `captcha` / `captchaCode` 即可
- **仅当服务端返回 `code == 1000` 时才要求验证码**（风控触发）
- 实测正常频率下未触发

### 7.2 图形验证码

前端逻辑显示验证码由 `userAuth.prereserve.captcha { code, data }` 返回，
`code` 是标识、`data` 是图片。

```python
import ddddocr

ocr = ddddocr.DdddOcr(show_ad=False)

def solve(image_bytes: bytes) -> str:
    return ocr.classification(image_bytes)
```

流程：`captcha {code,data}` → 解 base64 → `classification()` → 提交
`reserueSeat(captcha=<识别结果>, captchaCode=<code>)`

### 7.3 滑动验证码（若遇到）

ddddocr 提供两个滑块算法：

```python
import ddddocr

slide = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)

# 方式一：小滑块单独一张 png + 带坑位的背景图
gap_x = slide.slide_match(target_bytes, background_bytes)

# 方式二：一张带坑位的原图 + 一张完整原图
gap_x = slide.slide_comparison(target_bytes, fullpage_bytes)
```

拿到缺口坐标后需**模拟人类轨迹**（先加速后减速 + 随机抖动 + 不规则停顿），
否则行为风控会识别为机器人。参考实现：

```python
import numpy as np

def human_track(distance, steps=30):
    t = np.linspace(0, 1, steps)
    # ease-out：先快后慢
    pos = distance * (1 - (1 - t) ** 3)
    track = []
    for x in pos:
        track.append((int(x), int(np.random.randint(-2, 3))))
    return track
```

> **注意**：目前 traceint 在抢座环节未使用滑块验证，此为前瞻性准备。
> 若后续引入极验/易盾等第三方风控，需评估 AntiCAP、captcha-recognizer 等方案。

### 7.4 降级策略

验证码识别失败时：
1. 重试 3 次（每次换一张验证码）
2. 仍失败 → 降低轮询频率，等待 30 秒后重试
3. 连续触发风控 → 暂停任务并通知用户

---

## 8. 数据库设计

```sql
-- 用户（本系统账号）
users
  id, phone, password_hash, invite_code, status, created_at

-- 图书馆账号绑定
bindings
  id, user_id, sch_id, student_no, student_name,
  lib_user_id, status, created_at

-- 凭证池
credentials
  id, binding_id, cookie, user_agent,
  jwt_expire_at, sess_expire_at,
  last_check_at, health_status, source   -- auto/manual

-- 抢座任务
tasks
  id, user_id, name,
  targets      JSONB,   -- [{lib_id, name, prefer_names[], prefer_keys[]}]
  start_time, end_time, lead_ms, poll_interval_ms,
  repeat_rule, max_retry, stop_on_success,
  enabled, next_run_at, created_at

-- 执行记录
task_runs
  id, task_id, started_at, ended_at,
  result        -- success / failed / skipped / captcha
  seat_lib_id, seat_key, seat_name,
  attempts, error_msg, log

-- 预约记录
reservations
  id, user_id, task_id, lib_id, lib_name,
  seat_key, seat_name, reserved_at, cancelled_at

-- 通知配置
notify_channels
  id, user_id, type, config JSONB, events, enabled

-- 审计日志
audit_logs
  id, user_id, action, detail JSONB, ip, created_at
```

---

## 9. 通知机制

| 事件 | 触发时机 |
|---|---|
| `reserve_success` | 抢座成功，立即推送 |
| `reserve_failed` | 时段结束仍未成功 |
| `credential_expiring` | 凭证剩余 < 15 分钟 |
| `credential_expired` | 凭证失效，任务已暂停 |
| `captcha_triggered` | 触发验证码风控 |

渠道：企业微信机器人 / Server酱 / Bark / 邮件，用户可多选。

---

## 10. 部署

```
seatgrab/
├── backend/          FastAPI 服务 + 抢座引擎（同进程）
│   └── app/
│       ├── api/      路由
│       ├── engine/   调度器与执行器
│       ├── services/ traceint / 验证码 / 邮件
│       └── models.py 数据模型
├── frontend/         Vue3 + Element Plus
├── data/             SQLite 数据（挂载卷）
├── logs/             日志
├── .env              配置（从 .env.example 复制）
└── docker-compose.yml
```

**服务组成**

| 服务 | 说明 |
|---|---|
| `backend` | FastAPI + APScheduler，API 与抢座引擎同进程 |
| `frontend` | Nginx + Vue3 静态产物，反向代理 `/api` 到 backend |

**资源需求**：2 核 2G 足够（低频高并发负载，仅抢座时段有压力）。

**后端直连端口**：`BACKEND_PORT`（默认 8001），一般无需暴露，仅供调试。

**开机自启**

- Linux：`systemctl enable docker`，并给 compose 配 `restart: unless-stopped`（已内置）
- Windows：把 `start.bat` 放进启动文件夹，并开启 Docker Desktop 的开机自启

---

## 11. 风险与合规

| 风险 | 应对 |
|---|---|
| 学校禁止脚本抢座 | 明确告知用户；提供「提醒模式」（只通知不提交）作为合规替代 |
| 账号被平台封禁 | 控制频率；不并发；被封后自动暂停并通知 |
| 微信账号被封（采集器） | 使用小号；限制采集频率 |
| 打爆 traceint 服务器影响全校 | 全局 QPS 上限；单任务串行 |
| 凭证泄露 | 加密存储；前端永不回显完整 Cookie；日志脱敏 |
| 用户隐私 | 仅采集必要字段；提供注销与数据删除 |

**伦理提醒**：抢座本质上是与同学竞争公共资源。建议：
- 默认提供「只提醒不提交」模式
- 不做高频压测
- 优先保证「用户能到馆签到」，避免占座不到导致资源浪费

---

## 12. 实施路线

| 阶段 | 内容 | 优先级 |
|---|---|---|
| **P0** | 单用户抢座脚本（已完成：`seatgrab/`） | ✅ |
| **P1** | 凭证采集器（模拟器自动化） | 🔴 最高 |
| **P2** | API + 数据库 + 抢座引擎多任务化 | 🔴 |
| **P3** | 用户端页面（绑定 / 任务配置 / 状态） | 🟡 |
| **P4** | 验证码接入（ddddocr） | 🟡 |
| **P5** | 通知服务 | 🟡 |
| **P6** | 管理员面板 | 🟢 |
| **P7** | 监控告警、审计日志 | 🟢 |
