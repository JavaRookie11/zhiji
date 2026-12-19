# AI 短剧创作平台 — M0 底座 + M1 工坊/后台 + M2 充值 + M3 画布 + M4 一键成片 + M5 我的转绘

M0 目标（README §6）：**能注册登录、能充值、能扣积分调通一个模型**。
当前状态：M0 后端底座完成并通过端到端测试；支付 / 短信 / 模型全部走 mock 沙箱通道，真实凭证后补。
M1 目标：**我的图片 / 我的视频可查可管、运营后台可配置模型与计价**。M1 后端完成并通过测试，接口与后台说明见下文「M1」。
M2 目标：**套餐页、支付弹窗、订单、订阅、积分明细、账号设置**，商业闭环完整。M2 后端 + 前端完成并通过验收，见下文「M2」。
M3 目标：**我的画布**。已完成「项目 → 编辑器 → 节点/连线 → 画布内生图 → 保存/版本/编辑锁」的核心闭环；图像处理与视频后处理工具集尚未接入，见下文「M3」。

公开首页：`/`（复刻参考站 https://www.zhijitv.cn/ 的落地页：全屏背景视频、`知 几 其 神 乎`、顶部导航与登录弹窗），**未登录可直接浏览**；登录后的工作台在 `/workspace`。

## 进度总览（2026-12-12）

| 阶段 | 状态 | 交付 / 缺口 |
| --- | --- | --- |
| 公开落地页 | ✅ 完成 | 参考站同款首屏（本地视频/Logo）、6 项导航；未登录不强制跳登录，登录统一走 `/login` 密码页（落地页短信弹窗暂时关闭） |
| M0 底座 | ✅ 完成 | 注册登录、用户、积分账本、下单/回调、统一任务、模型网关、部署骨架（当前全部后端用例 41 项） |
| M1 我的图片 / 我的视频 + 运营后台 | ✅ 完成 | 工坊生成/记录/上传/下载、Seedance 合规、后台模型/通道/计价与留痕；前端验收通过 |
| M2 充值订阅 + 个人中心 | ✅ 完成 | 套餐/积分包/自定义充值、支付弹窗、订单、订阅、积分明细、账号设置（mock 支付） |
| M3 我的画布 | ✅ 主体完成 | 项目/画布、编辑器、节点/连线（拖拽端口 + 实时虚线 + 拖到空白新建并自动连线）、双击/Tab 加节点、右键菜单、拖文件入画布、复制/副本、撤销、自动保存/版本/编辑锁、画布内生图/生视频/语音/音乐/文本、图像处理 9 件、视频后处理 3 件、资产库文件夹/标签/批量入库、小地图（可拖动）/整理/快捷键；剩余体验项见「M3 未接入」 |
| M4 一键成片 | 🟡 核心闭环完成 | 项目创建弹窗、四步工作台、剧本导入/解析、资产 CRUD、分镜设计/确认、逐镜生成、时间线预览、ffmpeg 导出、预估/流水线接口；**真实 LLM 解析、Celery DAG/卡点/单点重试、BGM/字幕、资产变体/音色未接** |
| M5 我的转绘 | 🟡 核心闭环完成 | 首页、项目台、原片上传、资产提取/替换、音色库、分镜反推/编辑/生成、去字幕/超清、预设导出；**真实视频理解、2GB 分片上传、截帧、预设导入、批量导出未接** |
| M6 打磨上线 | ⬜ 未开始 | 压测、对账、监控、审核、备案 |

当前基线：后端 `pytest` **43 passed**；前端 CDP 验收 **136/136 通过**（落地页 12 + 全局 JS 异常 1 + 后台 20 + 图片/视频 22 + M2 22 + M3 37 + M4 11 + M5 11）。

## UI 体验优化清单（交给下一模型）

> 目标：让页面更像一个能持续用的产品，而不是“功能刚跑通”的演示。  
> 约束：**不改 API / DB / 任务状态字段**；保留现有 `data-testid`（E2E 直接依赖）；每项改完跑对应 E2E，必要时补新截图到 `web/.e2e/`。  
> 优先级：先做 P0 的 1–4，再做 P1，最后 P2；P0 不做完不要大规模换肤。

### P0（先做，收益最大）

| # | 页面 / 文件 | 现在的问题 | 建议改法 | 验收 |
| --- | --- | --- | --- | --- |
| 1 | `/workspace` [workspace.vue](web/pages/workspace.vue) + [layouts/default.vue](web/layouts/default.vue) | 旧版“M0 商业闭环演示”还在：页面内又画了一套品牌/积分/退出，和全局顶部导航重复；没有图片、视频、画布、成片、转绘入口 | 删掉页面内旧顶栏，只保留全局导航；改成真正的首页：问候语 + 可用/冻结积分卡 + 5 个快捷入口（我的图片/视频/画布/一键成片/转绘）+“继续上次创作” + 最近任务/项目；积分流水放下方 | ✅ 已完成（2026-12-19）：不再出现重复的用户名/退出；5 个入口可跳转；375/768/1280 宽度不横向溢出；`dashboard` E2E 通过 |
| 2 | 全局导航 [layouts/default.vue](web/layouts/default.vue) | 9 个链接平铺，窄屏会挤/换行；右上角只有昵称+退出，没有积分；当前页高亮太弱 | 导航加“可用积分”胶囊；用户区改成下拉（账号/订单/退出）；窄屏用横向滚动或“更多”；当前项加底部指示线；补 `:focus-visible` | ✅ 已完成（2026-12-19）：768 以下导航可操作、不把页面撑宽；积分和退出都能点到；所有路由 active 正确 |
| 3 | 全站加载/空态/错误 | 大量“加载中…”纯文字；成功提示 `alert-ok` 常驻；失败没有重试按钮 | 统一 Skeleton 卡片（列表/详情）；空态用「图标 + 一句解释 + 主按钮」；错误态给“重试”；成功提示改 2–3 秒 toast，不长期占位 | ✅ 已完成（2026-12-19）：列表加载无布局跳动；空态 CTA 能真正创建；失败可重试；成功提示自动消失 |
| 4 | 创建/编辑弹窗（[my-redraw/index.vue](web/pages/my-redraw/index.vue)、[my-dramas.vue](web/pages/my-dramas.vue)、[my-canvas/index.vue](web/pages/my-canvas/index.vue)、后台各弹窗） | 打开后焦点还在页面；不支持 Enter 提交/Esc 关闭；按钮 loading 文案不统一；缺少“提交中”防重复 | 打开自动聚焦第一个输入；Enter 提交、Esc 关闭；提交中禁用所有操作并显示“创建中…”；校验信息放字段下方；关闭时若已填内容二次确认 | ✅ 已完成（2026-12-19）：键盘可完成一次创建；连点两次只产生一条项目；Esc 可按预期关闭 |

> P0 完成记录（2026-12-19）：新增 `components/SkeletonList.vue` / `EmptyState.vue` / `ErrorState.vue` / `ToastHost.vue`、`composables/useToast.ts` / `useDialog.ts`；工作台首页重写、全局导航加积分胶囊与用户下拉、全站列表页换骨架屏 / 空态 / 错误重试、成功提示改 toast、创建弹窗支持自动聚焦 / Enter 提交 / Esc 关闭 / 填过内容二次确认。截图见 `web/.e2e/p0-*.png`，全量 `node scripts/e2e-m1.mjs all` 136/136 通过。
> 工作台的「M0 充值 / 生图演示面板」没有删除，收进页面底部可折叠的「快捷工具」里（默认收起），以免旧 M0 验收脚本失效；确认不需要后可直接移除。

### P1（P0 之后做）

| # | 页面 / 文件 | 现在的问题 | 建议改法 | 验收 |
| --- | --- | --- | --- | --- |
| 5 | 支付弹窗 [PaymentDialog.vue](web/components/PaymentDialog.vue) | 二维码区是斜纹占位 + 直接展示 `weixin://...` 长串；有倒计时但没有“复制订单号/手动刷新状态/成功态动画” | 二维码区做成正式卡片（mock 时明确“演示码”角标）；订单号可复制；加“我已完成支付，刷新状态”；支付成功切到成功态（对勾 + 发放积分/订阅说明）；移动端自适应 | 倒计时正常；复制成功有反馈；轮询/手动刷新能进入 paid；成功后不再展示未支付操作 |
| 6 | 图片/视频记录 [MediaRecordCard.vue](web/components/MediaRecordCard.vue)、[my-images.vue](web/pages/my-images.vue)、[my-videos.vue](web/pages/my-videos.vue) | “查看原图/查看视频”直接开新标签；不能前后切换素材；右侧单列卡片很空；没有复制提示词 | 点击卡片进 Lightbox：图片缩放、视频播放、前后切换、复制提示词、下载、删除；记录区宽屏改 2 列；移动端单列；保留现有下载逻辑 | 键盘 Esc/左右可用；下载文件名正确；多素材可前后切换；删除仍确认 |
| 7 | 我的图片/视频布局 | 左侧工具面板在视频页内部单独滚动，右侧记录区空；表单字段多但没有分组 | 桌面左侧 sticky、右侧独立滚动；把“模型/尺寸/时长”收成 2 列紧凑设置；提示词/参考图分区；移动端上下堆叠；预估积分固定底部 | 1440 宽两栏不互相挤；768 以下单栏；预估积分始终可见 |
| 8 | 画布编辑器 [canvas/[canvasId].vue](web/pages/my-canvas/[id]/canvas/[canvasId].vue) | 空画布没有引导；选中节点后操作分散在右键/卡片底部；工具栏按钮多但分组弱；撤销/重做没有“当前可撤销动作” | 空画布加 3 步引导（双击加节点/拖端口连线/拖文件入画布）；选中节点顶部显示快捷操作（复制/删除/图像处理）；工具栏按“编辑/视图/生成”分组；自动保存状态用颜色点+文案；小地图点击定位 | 空画布引导可关闭；选中节点操作不需右键也能完成；保存状态明确；快捷键面板同步 |
| 9 | 一键成片/转绘项目台 [drama/[id].vue](web/pages/drama/[id].vue)、[my-redraw/[id].vue](web/pages/my-redraw/[id].vue) | 步骤只有标签/小圆点，缺少整体进度；长列表没有吸顶操作栏；生成中/失败状态不够醒目；离开页面没有未保存提示 | 顶部步骤条改成“完成/进行中/待处理 + 数量/百分比”；长列表加 sticky 操作栏（批量生成/导出）；生成中显示转圈+预计时间，失败给重试；有未保存改动离开时 confirm | 步骤状态与后端一致；批量操作不因滚动丢失；失败可重试；误离开有提示 |

### P2（收口/打磨）

| # | 页面 / 文件 | 建议 |
| --- | --- | --- |
| 10 | 落地页 [index.vue](web/pages/index.vue) + `web/public/landing/` | 背景视频加 poster/加载失败兜底；降低首屏视频体积或延迟加载；CTA hover/按压反馈；不要恢复已关闭的短信登录弹窗（登录统一走 `/login`） |
| 11 | 运营后台 [admin/models.vue](web/pages/admin/models.vue)、[admin/pricing.vue](web/pages/admin/pricing.vue) | 表格加筛选/搜索/分页（后端支持的话）、sticky 表头、空态/错误态；危险操作统一确认弹窗；窄屏横向滚动而不是挤压 |
| 12 | 视觉系统 [assets/css/main.css](web/assets/css/main.css) + 全局组件 | 收敛紫色描边/发光使用范围；统一圆角、间距、阴影、按钮层级；增加 hover/active 过渡；统一页面标题区；补 `prefers-reduced-motion` |
| 13 | 可访问性 | 弹窗 focus trap、aria-label、键盘可操作；图片 alt；表单 label 关联；深色对比度检查；按钮 loading 时 aria-busy |
| 14 | 性能/小交互 | 列表图片 `loading="lazy"`、视频 `preload="metadata"`；页面隐藏时暂停任务轮询；复制订单号/提示词成功 toast；骨架屏；滚动到顶部/加载更多提示 |

### 交给下一模型的验收门禁

```powershell
cd E:\project\web
# 至少跑改动相关的模块；全量：
node scripts\e2e-m1.mjs all
```

- 不允许删除或改坏现有 `data-testid`。
- 不允许改 API 路径/字段、任务状态值、数据库结构。
- 每个 P0 项改完补 1 张截图到 `web/.e2e/`，并在本清单对应行勾掉。
- 视觉改动以真实截图为准，不以“代码通过编译”为准。

## 目录

```
project/
├── api/            FastAPI 后端（app/ 业务代码，tests/ 测试，requirements.txt 锁定依赖）
├── worker/         Celery Worker / Beat（轮询任务、关单、积分过期、兜底重扫）
├── web/            Nuxt 3 前端（C 端演示页 + pages/admin 运营后台，同一个应用）
├── db/             schema.sql（65 张表）+ seed.sql（初始数据），DDL 的唯一来源
├── deploy/         Dockerfile.api / docker-compose.yml / nginx.conf（云无关）
└── scripts/        dev-start.ps1 / init-db.ps1（Windows 本地开发）
```

## 公开落地页（参考站复刻）

未登录访问 `/` **不再强制跳登录**，直接展示与 https://www.zhijitv.cn/ 对齐的落地页：

- 整屏背景视频（`web/public/landing/index.mp4`，约 22MB）+ 参考站同款深色渐变遮罩与底部压暗；视频加载完成淡入。
- 顶部：`ZHIJI` Logo（`logo_full_left.png`）、6 项导航（我的画布 / 我的转绘 / 我的图片 / 我的视频 / 一键成片 / 充值订阅）、橙色「登录 / 注册」胶囊按钮。
- 中央：`知 几 其 神 乎`（`min(100px, 8vw)` / 900）、副标题「万般创意，皆可成像；知几，让未来触手可及。」、幽灵按钮「开始创作 →」。
- 底部：山东躬行元跞科技发展有限公司。
- 登录入口：**落地页登录弹窗暂时关闭**（`pages/index.vue` 的 `authModalEnabled = false`）。未登录点导航 / 「登录 / 注册」/「开始创作」都直接去 `/login`（密码登录 + 验证码登录），并带 `redirect` 回跳；AuthModal 组件与逻辑保留，改回 `true` 即可恢复。
- 登录态：右上角变为「进入工作台」；点击进入 `/workspace`。应用内顶部导航的「工作台」也指向 `/workspace`，品牌 Logo 指回落地页。

实现：`web/pages/index.vue`、`web/components/AuthModal.vue`（暂不启用）、`web/public/landing/*`；`/` → `/workspace` 的迁移已同步到布局、登录 / 注册跳转与验收脚本。

验收：`node E:\project\web\scripts\e2e-m1.mjs landing`（12 项）；截图 `landing-home.png`。

## 本地启动

1. 启动 MySQL 8.0 与 Redis（Windows 便携版在 `E:\tools`）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File E:\project\scripts\dev-start.ps1
   ```
2. 初始化数据库（首次或需要重建时）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File E:\project\scripts\init-db.ps1
   ```
3. API 文档：`http://127.0.0.1:8000/docs`，健康检查：`/healthz`。
4. 前端：`http://127.0.0.1:3000` 是公开落地页（无需登录）；登录后的工作台 `/workspace`，运营后台 `/admin`。
   ```powershell
   cd E:\project\web
   npm run dev            # 如 npm 不在 PATH，用 Node 直接跑：node node_modules\nuxt\bin\nuxt.mjs dev --host 127.0.0.1 --port 3000
   ```

`TASK_RUNNER=thread` 时不启 Celery 也能跑通任务闭环（API 进程内起线程轮询）；
部署环境用 `TASK_RUNNER=celery`，由 `worker/` 消费。

## Git 工作流

- 仓库已初始化，主分支 `main`；当前基线 commit：`init: M0-M5 baseline`（`8719cf1`）。
- 远端：`origin` → `https://github.com/JavaRookie11/zhiji.git`，`main` 已推送到 `origin/main`。
- 换机器/重新克隆后，用 `git push` 前先配好 GitHub 登录（浏览器授权、SSH 或 credential helper）；不要把 token 写进仓库。
- 之后每完成一个有功能/行为变化的模块就提交并推送一次；commit message 写清具体改动：
  - `feat: 画布支持节点拖线连接`
  - `fix: 支付回调重复处理`
  - `feat: 转绘支持资产替换`
  - `refactor: 画布服务变量与注释整理`
- **只改变量命名/注释、不改逻辑的整理不单独 commit、不单独 push**；先留在本地工作区，等下一次有功能或修复时一起提交，避免历史里全是命名迁移。
- `.gitignore` 已排除 `.env`、`secrets/`、`*.pem`、`*.key`、`.venv/`、`node_modules/`、`.nuxt/`、`.e2e/`、`api/app/static/uploads/`、`data/`、日志。
- 不要把真实密钥、上传素材、测试截图提交进 Git。

## 验收

```powershell
E:\project\api\.venv\Scripts\python.exe -m pytest E:\project\api\tests -q
```

覆盖：计价公式（8 项）+ 端到端闭环（注册 → 下单 → 待支付拦截 → Native 下单 → 验签失败拒绝 →
回调发积分 → 重复回调幂等 → 预估积分 → 预扣 → Idempotency-Key 幂等 → 轮询结算 →
失败全额退回 → 流水与账本对账不变式；另有余额不足、订阅开通与拦截、自定义充值）。

## M1：我的图片 / 我的视频 / 运营后台

### 工坊接口（前缀 /api/v1，需用户 token；`GET /image-studio/models`、`GET /video-studio/models` 例外，公开可读）

| 能力 | 接口 |
| --- | --- |
| 模型列表 | `GET /image-studio/models`、`GET /video-studio/models` |
| 生成 | `POST /image-studio/generate`、`POST /video-studio/generate`（支持 `Idempotency-Key`；入参 `reference_asset_ids`，视频另有 `first_frame_asset_id`，传了素材就以实际素材数覆盖 `reference_image_count`） |
| 生成记录 | `GET /image-studio/records`、`GET /video-studio/records`（`q` 按提示词搜索、`cursor` 游标、`limit` 1-100） |
| 删除记录 | `DELETE /image-studio/records/{task_no}`、`DELETE /video-studio/records/{task_no}`（软删除，写 `tasks.deleted_at`） |
| 任务查询 / 取消 | `GET /image-studio/tasks/{task_no}`、`POST /image-studio/tasks/{task_no}/cancel`（video 同） |
| 素材下载 | `GET /images/{asset_id}/download`、`GET /videos/{asset_id}/download`（`filename` 带扩展名；`expires_at` 目前恒为 `null`） |
| 素材上传 | `POST /image-studio/upload/image`、`POST /video-studio/upload/{image,video,audio}`（multipart，落本地 `/static/uploads/`，校验格式与大小；图片回传后端解析的 `width` / `height`，并带 `format`） |
| Seedance 合规 | `POST /video-studio/reference-assets/seedance-compliance`（请求与响应项都带 `asset_id`） |

参考素材入参的校验规则：素材必须属于当前用户、未删除、类型匹配、不能重复（别人的素材 404 / 类型不对或重复 400）；视频首帧要求模型 `supports_first_frame`，否则 44002，且首帧不能同时出现在 `reference_asset_ids` 里。首帧计入参考图数量。

素材地址是相对路径（如 `/static/uploads/xxx.png`），前端要拼成 `http://127.0.0.1:8000` 才能显示。

### 运营后台（前缀 /api/v1/admin，独立鉴权）

后台走 `admin_users` + `admin_sessions`（会话 12 小时），**与 C 端 token 不通用**；写操作要求角色 `super_admin` 或 `operator`，其他角色只读。

- 登录：`POST /admin/auth/login` → `{token, expires_in, admin}`；`POST /admin/auth/logout`；`GET /admin/me`
- 供应商：`GET /admin/providers` → `[{id, provider_key, name, type, base_url, priority, status}]`
- 模型：`GET / POST /admin/models`，`PATCH /admin/models/{id}`（只带要改的字段；`model_key`、`capability` 建库后不可改），`DELETE /admin/models/{id}` 是**下线**（`status=0` 且 `is_visible=0`，不物理删除）
- 通道：`GET /admin/model-channels?model_id=`，`POST`，`PATCH /admin/model-channels/{id}`（只带要改的字段；`model_id`、`provider_id` 不可改），`DELETE` 同样是下线
- 计价：`GET / POST /admin/model-pricing`，`PATCH /admin/model-pricing/{id}`，`GET /admin/model-pricing/{id}/history`；入参支持 `effective_from` / `effective_to`（ISO 8601）
- 改价留痕：每次新增 / 改价都写 `model_pricing_history`（`before` / `after` / `operator_id` / `reason`）+ `audit_logs`
- PATCH 语义：未传的字段保持不变；**显式传 `null` 会清空** `max_points` / `cost_formula` / `effective_from` / `effective_to`；其余字段（`unit_points`、`min_points`、`cost_fen`、`status`、`billing_mode`、`rounding`、`formula`、模型的 `status` / `sort_order` / `is_visible` / `provider_id`、通道的 `priority` / `weight` / `status`）传 `null` 直接报 400。

本地开发后台账号 `admin`，口令用脚本设置（口令不要写进仓库）：

```powershell
E:\project\api\.venv\Scripts\python.exe E:\project\scripts\set-admin-password.py admin '<口令>'
```

本地开发口令已设置，并记录在本地 `.env` 的 `ADMIN_DEV_PASSWORD`（`.env` 已被 gitignore，不进仓库）；验收脚本的口令也从这里读。

### M1 测试

`tests/test_m1_studio_admin.py`：记录搜索 / 下载 / 软删除、上传与格式拒绝、Seedance 合规校验、
后台登录与模型计价 CRUD、模型下线。

`tests/test_m1_gaps.py`：上传回传宽高与格式、合规校验带 `asset_id`、参考素材入参（归属 / 类型 / 重复校验、
参数真的带到任务里）、首帧图入参与网关能力校验、后台 `/admin/providers` 与 PATCH 空值语义、
计价系数表与能力声明的一致性（逐个可选值打预估接口确认不再 44002）。与 M0 / M2 / M3 / M4 用例合计 41 项通过。

### M1 前端

- C 端：`pages/my-images.vue`、`pages/my-videos.vue`（记录搜索、预览、下载、删除、上传）
- 后台：`pages/admin/**` + `layouts/admin.vue` + `composables/useAdminApi.ts` + `middleware/admin.ts`
- C 端与后台是同一个 Nuxt 应用，本地开发统一 `npm run dev`（`http://127.0.0.1:3000`，后台在 `/admin`）

### M1 前端验收脚本（CDP 驱动本机 Chrome/Edge）

```powershell
# 公开落地页（不强制登录 / 登录弹窗 / 工作台跳转）
node E:\project\web\scripts\e2e-m1.mjs landing
# 后台页面（口令默认读本地 .env 的 ADMIN_DEV_PASSWORD；也可用 E2E_ADMIN_PWD 覆盖）
node E:\project\web\scripts\e2e-m1.mjs admin
# 我的图片 / 我的视频
node E:\project\web\scripts\e2e-m1.mjs media
# 全量（落地页 + 后台 + 图片/视频 + M2 + M3）
node E:\project\web\scripts\e2e-m1.mjs all
# 另一份独立的媒体页闭环脚本（自带注册充值与下载断言）
node E:\project\web\scripts\e2e-media.mjs
```

截图落在 `E:\project\web\.e2e\`（已加入 .gitignore）。

最近一次全量结果：**136/136 通过**（落地页 12 + 后台 20 + 图片/视频 22 + M2 22 + M3 37 + M4 11 + M5 11，另有 1 项全局「页面无 JS 运行时异常」检查；页面均无 JS 运行时异常）；后端 `pytest` 43 项通过。分模块明细见下文「M2 验收」「M3 验收」。

## M2：充值订阅 + 个人中心

M2 目标（README §6）：**套餐页、支付弹窗、订单、订阅、积分明细、账号设置**，商业闭环完整。
支付仍是 mock 通道（`PAYMENT_PROVIDER=mock`），真实微信 / 支付宝凭证齐了只需替换 `payment/real.py`。

### M2 接口（前缀 /api/v1）

| 能力 | 接口 |
| --- | --- |
| 订阅档位 | `GET /packages/list?cycle=yearly\|monthly`（seed 为 5 档年付 + 5 档月付） |
| 积分包 | `GET /packages/credit-packs`（4 档：¥50 / ¥100 / ¥500 / ¥1000） |
| 当前订阅 | `GET /packages/subscription`（无订阅返回 `null`）；`POST /packages/subscription/cancel` 设为到期取消 |
| 下单 | `POST /orders/subscribe`（`{product_code}`）、`POST /orders/credit-pack`（`{product_code}` 或 `{points}`，1 元 = 20 积分，最低 1 元） |
| 订单 | `GET /orders/list?page&page_size`、`GET /orders/pending`、`GET /orders/{id}`、`GET /orders/{id}/status`（轮询用）、`POST /orders/{id}/cancel` |
| 支付二维码 | `POST /orders/{id}/{wechat,alipay}/qrcode`、`POST /orders/{id}/refresh-qrcode`（mock 通道返回的是**唤起链接**，不是二维码图片） |
| mock 支付 | `POST /pay/mock/{order_no}/paid`（仅 mock 通道；真实环境没有此接口） |
| 积分 | `GET /credits/balance`（含 `by_source`）、`GET /credits/transactions?cursor&limit&change_type`、`GET /credits/expiring` |
| 账号 | `GET /me`、`PATCH /me`、`POST /me/avatar/upload`（字段名 `file`）、`POST /auth/phone/change` |

**边界语义**（后端测试 / 前端验收均覆盖）：

- 有待支付订单再下单 → **43004 / HTTP 409**，响应 `data.orders` 带出待支付订单供前端选择继续支付。
- 已有生效订阅再买订阅 → **46002 / HTTP 409**（一期不支持变更套餐，到期后再买）。
- 支付回调幂等：同 `channel + transaction_id` 只发一次积分；金额不符 **43005**；重复回调返回 `duplicate: true`。
- 订单 15 分钟超时：`GET/POST` 时惰性关单 + `worker.close_expired_orders` 定时关单。
- 换绑手机号：`old_phone` 必须是本账号手机号、`new_phone` 不能被注册、验证码必须发到**新号**（`scene=bind`）。
- 订阅积分 31 天有效、充值积分 365 天有效；取消订阅只置 `cancel_at_period_end=1`，本期权益保留到到期。

### M2 前端

- 套餐：`pages/packages.vue`（年付/月付切换、5 档卡片与权益、积分包、自定义充值、当前订阅与取消）
- 支付弹窗：`components/PaymentDialog.vue`（微信/支付宝切换、二维码占位 + **支付倒计时**、取消订单、mock 模拟支付、成功后提示「已发放 N 积分」）
- 订单：`pages/orders.vue`（订单号 / 类型 / 商品 / 金额 / 支付方式 / 状态 / 创建时间 / 支付时间；待支付可继续支付或取消）
- 积分：`pages/credits.vue`（可用与冻结、赠送/订阅/充值三来源分布、即将过期批次、流水按类型筛选 + 游标分页 + 关联订单/任务）
- 个人中心：`pages/account.vue`（手机号、注册时间、余额、订阅、头像上传、昵称修改、换绑手机号、积分/充值快捷入口、退出登录）
- 顶部导航新增「套餐 / 订单 / 积分」入口；页面均走 `middleware/auth`。

### M2 验收

```powershell
# 后端（含 M2 新增：套餐列表、订单生命周期、订阅取消、积分流水）
E:\project\api\.venv\Scripts\python.exe -m pytest E:\project\api\tests -q   # 43 passed

# M2 前端（套餐 / 订单 / 积分 / 个人中心）
node E:\project\web\scripts\e2e-m1.mjs m2

# 全量：运营后台 + 我的图片/视频 + M2 + M3
node E:\project\web\scripts\e2e-m1.mjs all
```

后台口令默认从本地 `.env` 的 `ADMIN_DEV_PASSWORD` 读取（也可用 `E2E_ADMIN_PWD` 覆盖）。`pytest` 里的后台用例现在会临时改口令并在结束时**还原**，不再把本地后台口令改掉。

最近一次结果：**E2E 136/136 通过**（落地页 12 + 运营后台 20 + 我的图片/视频 22 + M2 22 + M3 37 + M4 11 + M5 11 + 全局 JS 异常检查 1），后端 `pytest` **43 passed**。截图在 `E:\project\web\.e2e\`（`m2-packages-pay.png`、`m2-orders.png`、`m2-credits.png`、`m2-account.png`）。

## M3：我的画布（主体完成）

M3 目标（README §6）：**项目列表、编辑器（节点/连线/撤销/保存）、资产库、节点内生图生视频、图像处理工具集**。
本轮把 M3 主体做完：核心编辑器 + 图像处理 9 件 + 视频后处理 3 件 + 语音/音乐/文本节点 + 资产库文件夹/标签/批量入库 + 小地图/整理画布/快捷键；剩下的只是体验增强项，见「M3 未接入」。

### M3 接口（前缀 /api/v1/canvas-studio）

| 能力 | 接口 |
| --- | --- |
| 节点类型 | `GET /node-types`（来自 `canvas_node_types`，13 种节点带端口 `handles`，加节点不改前端） |
| 项目 | `GET /projects?keyword&sort=last_edited\|created_at&order&page&page_size`、`POST /projects`（**同时创建默认画布**）、`GET /projects/{id}`、`PATCH /projects/{id}`、`DELETE /projects/{id}`（软删 + 级联软删画布） |
| 画布 | `GET /projects/{id}/canvases`、`POST /projects/{id}/canvases`、`GET /projects/{id}/canvases/{cid}`（带 `graph`）、`PUT /projects/{id}/canvases/{cid}` |
| 版本 | `GET /projects/{id}/canvases/{cid}/versions`、`POST .../versions/{vid}/restore`（保留最近 30 个） |
| 编辑锁 | `POST /projects/{id}/canvases/{cid}/lock`（心跳续期，TTL 120s）、`DELETE .../lock?owner=` |
| 画布内生成 | `POST /generate/{image,video,voice,music,text}`（入参 `canvas_id` / `node_id` / `model_key` / `prompt` / `params` / `reference_asset_ids` / `first_frame_asset_id`） |
| 图像处理 | `POST /image/process`（`asset_id` + `operation` + `params`；操作：crop / grid / annotate / upscale / outpaint / matting / erase / redraw / panorama） |
| 视频后处理 | `POST /video/{enhance,subtitle-erase,remake}`（`asset_id` + `params`，ffmpeg 本地处理） |
| 生成历史 | `GET /history?canvas_id&type&page&page_size`（按任务 `project_type=canvas, project_id=canvas` 聚合，带 `node_id`） |
| 资产 | `GET /assets?asset_type&keyword&folder_id&unfiled&tag`、`PATCH /assets/{id}`（改名 / 文件夹 / 标签）、`POST /assets/batch-save`（批量归档） |
| 文件夹 / 标签 | `GET/POST /folders`、`DELETE /folders/{id}`（最多 3 级）、`GET/POST /tags`、`DELETE /tags/{id}` |
| 上传 | `POST /upload/{image,video,audio}`（multipart，字段名 `file`） |

**画布数据与并发语义**：

- `graph` 是整图 JSON：`{nodes:[{id,type,x,y,data}], edges:[{id,source,target,sourceHandle,targetHandle}], viewport:{x,y,zoom}}`。
- 保存带 `version` 乐观锁：旧版本再保存 → **46002 / HTTP 409**，`data.version` 返回服务端当前版本；失败保存不推进版本。
- `snapshot=true` 才写 `canvas_versions`（手动保存）；自动保存每 1.5s 只更新整图，不产生快照。
- 图校验：禁止自环、连线两端必须是画布内节点、节点 ≤500 / 连线 ≤1000 / JSON ≤4MB。
- 项目封面自动取画布内第一个 `data.result_url / url`。
- 编辑锁按 `owner`（每个标签页一个 sessionStorage id）；他人持有未过期锁 → 409 并提示「此画布已在其他标签页或浏览器中打开」。
- 画布内生成：任务写 `project_type=canvas` + `project_id=canvas_id`，`params` 带 `canvas_id` / `node_id`；上游文本节点在提示词为空时自动作为 prompt，上游图片节点自动作为 `reference_asset_ids`，视频节点可选「用第一张输入图作首帧」。语音 / 音乐写 `output_type=audio`（语音带 `prompt_chars`），文本写 `output_type=text`（带 `max_tokens`）。
- 生成结果由前端轮询 `GET /tasks/{task_no}` 写回节点 `result_url` / `asset_id`；文本结果会拉取 `.txt` 内容显示，音频/视频用对应播放器；结果随画布自动保存，刷新可还原。
- **图像处理是本地真实处理**（Pillow）：裁剪 / 宫格 / 标注 / 放大 / 扩图 / 抠图 / 擦除 / 重绘 / 全景，不扣积分、不经过模型；产出登记为 `source=derived` 素材。重绘 / 抠图是本地近似效果，AI 质量仍要接模型。
- **视频后处理是本地 ffmpeg**：增强 = 2x/4x lanczos，去字幕 = 底部条带模糊，重拍 = 轻微推近重编码；同步执行，输入上限 300MB / 4 分钟超时。

### M3 前端

- 项目列表：`pages/my-canvas/index.vue`（搜索、排序、3 列卡片、封面、相对时间、新建弹窗、重命名、删除确认、空态）
- 编辑器：`pages/my-canvas/[id]/canvas/[canvasId].vue`
  - 节点库（后端 schema 下发）、拖拽移动、画布平移/滚轮缩放（20%–250%）/适应画布、右下角缩放条
  - **LibTV 式拖拽连线**：从输出端口按住拖出实时虚线；拖到输入端口 / 节点主体（自动选第一个兼容输入）松手即连；拖到空白弹出按端口类型过滤的节点选择器，选完自动连线。保留点击端口连线作为备用操作。
  - **双击空白 / Tab**：在指针位置或视口中心打开节点选择器（搜索 + 14 种节点），选中即放置。
  - **右键菜单**：空白处添加节点 / 上传素材 / 整理画布 / 适应画布；节点上创建副本（含连线）/ 复制 / 图像处理 / 删除。
  - **拖文件进画布**：图片 / 视频 / 音频直接上传并落在鼠标位置，自动生成上传节点。
  - **复制粘贴 / 副本**：`Ctrl+C` / `Ctrl+V` / `Ctrl+D`（副本保留上下游连线），`Delete` 删除，`Esc` 关闭菜单。
  - 拖线时高亮兼容输入端口；小地图支持拖动平移；快捷键面板同步更新。
  - **节点 UI（LibTV 风格）**：标题在卡片外、圆形「+」端口、深色卡片 + 占位图标；选中生成节点时卡片下方浮出 composer（参考 / 提示词 / 模型参数 / 预估积分 / 圆形发送）。
  - **连线流光 / 输入图与 @ 引用**：连线叠动态流光；视频/图片生成读取上游图片节点（按 handle 识别首帧），composer 显示已读取输入图；提示词支持 `@` 引用画布内图片节点或素材库图片，`@` 选择器把素材写入 `mention_refs` 并随 `reference_asset_ids` 提交。
  - 撤销/重做（50 步）、`Ctrl+Z` / `Ctrl+Shift+Z` / `Ctrl+S` / `Delete` / `Esc`
  - 1.5s 自动保存 + 手动保存生成版本；保存状态（已保存/未保存/保存中/冲突）、冲突提示与刷新入口
  - 编辑锁：进入时获取、60s 心跳、离开释放；被占用时整页遮罩
  - 左栏三页签：节点 / 历史资产（按画布聚合，可加入画布）/ 我的资产（文件夹/标签筛选、勾选批量入库、单素材归档、加入画布）
  - 版本抽屉：列表 + 回滚；快捷键面板（`?`）；小地图；整理画布（按连线深度自动布局）
  - 节点内能力：文本编辑、图片/视频/音频上传、文生图 / 图生图（参考图）、文生视频 / 首帧生视频、语音合成、音乐生成、AI 文本、输出节点汇总
  - 图像工具：图片节点上的「图像处理」弹窗（9 种操作 + 结果预览 + 应用回节点）；视频节点上的增强 / 去字幕 / 重拍
- 顶部导航新增「画布」入口。

### M3 验收

```powershell
# 后端（项目/画布/版本/锁 + 工具集 + 资产库）
E:\project\api\.venv\Scripts\python.exe -m pytest E:\project\api\tests -q   # 43 passed

# M3 前端
node E:\project\web\scripts\e2e-m1.mjs m3

# 全量
node E:\project\web\scripts\e2e-m1.mjs all
```

`tests/test_m3_canvas.py`：节点类型下发、项目/画布 CRUD、乐观锁冲突、版本快照与回滚、自环/悬空连线拒绝、编辑锁抢锁/心跳/释放、画布内生成 → 任务参数 → 历史 → 资产。
`tests/test_m3_tools.py`：图像处理 9 种操作与 derived 素材、视频增强/去字幕/重拍、语音/音乐/文本生成与历史。
`tests/test_m3_assets.py`：3 级文件夹、标签、单素材归档、按文件夹/标签筛选、批量入库、删除约束。

最近一次结果：**E2E 136/136 通过**（落地页 12 + 运营后台 20 + 我的图片/视频 22 + M2 22 + M3 37 + M4 11 + M5 11 + 全局 JS 异常检查 1），后端 `pytest` **43 passed**。M3 截图：`m3-canvas-empty.png`、`m3-canvas-empty-text.png`、`m3-canvas-text-node.png`、`m3-canvas-result.png`、`m3-mention.png`、`m3-image-process.png`、`m3-video-enhance.png`、`m3-tools.png`、`m3-assets.png`、`m3-canvas-list.png`。

### M3 未接入（剩余体验项）

| 缺口 | 说明 |
| --- | --- |
| 推演类提示词模板 | 画面推演 3 秒后 / 5 秒前、剧情四宫格、角色三视图、多机位九宫格等还没做成菜单；当前可用「AI 文本节点 + 图片生成节点」手工组合 |
| 对话式改图入口 | 「将背景改为雪夜」这类指令改图还没有独立入口，可用图片生成节点的参考图 + 提示词完成 |
| 画布交互增强 | 框选多选、分组、全屏、小地图点击定位、节点级多版本历史未做（撤销 / 版本回滚已覆盖） |
| 图像处理质量 | 重绘 / 抠图 / 扩图是 Pillow 本地近似实现，不是 AI 质量；接真实模型后替换 |
| 多人协作 | 一期只做单画布单编辑器（编辑锁），WebSocket + CRDT 留二期 |

## M4：一键成片（核心闭环完成，简化编排）

M4 目标（README §6）：**创建弹窗、工作台四步、DAG 编排、卡点、导出**，从剧本跑到成片。
本轮先做「可跑通、可验收」的同步闭环：剧本导入 → 确定性解析出分集/分场/分镜 → 资产 CRUD → 分镜确认 → 逐镜生成（mock 视频）→ 时间线组装 → ffmpeg 导出 MP4。完整 Celery DAG、真实 LLM 解析与逐镜成本控制见「M4 未接入」。

### M4 接口（前缀 /api/v1/drama）

| 能力 | 接口 |
| --- | --- |
| 项目 | `GET/POST /projects`、`GET/PATCH/DELETE /projects/{id}`、`GET /projects/{id}/overview`、`POST /projects/{id}/estimate` |
| 剧本 | `POST /projects/{id}/script/import`（粘贴/上传文本，按「第 N 集 / 第 N 章」切分）、`POST /projects/{id}/script/parse`（确定性切分分场/分镜）、`GET /projects/{id}/episodes`、`PATCH /episodes/{eid}`、`POST /episodes/{eid}/approve` |
| 资产 | `GET/POST /projects/{id}/assets`、`PATCH/DELETE /assets/{aid}`（角色 / 道具 / 场景，形象图用素材 id） |
| 分镜 | `GET /projects/{id}/storyboard?episode_id`、`POST /projects/{id}/episodes/{eid}/storyboard/approve`、`POST /shots`、`PATCH/DELETE /shots/{sid}`（prompt / 时长 / 分辨率 / 模型 / refs） |
| 镜头生成 | `POST /shots/{sid}/generate`（走统一任务、扣积分）、`POST /shots/generate-pending`、`GET /shots/{sid}/versions`、`POST /shots/{sid}/versions/{vid}/select` |
| 时间线 | `POST /projects/{id}/episodes/{eid}/timeline/build`、`GET .../timeline`（按已选用版本排序） |
| 导出 | `POST /projects/{id}/episodes/{eid}/export`（ffmpeg concat → MP4）、`GET /projects/{id}/exports` |
| 流水线 | `GET /projects/{id}/pipeline`、`POST .../pipeline/start`、`POST .../pipeline/steps/{step}/approve`、`POST .../pipeline/cancel` |

**实现语义**：

- 项目创建支持方案 §2.5.2 的主要字段：名称 / 风格 / 比例 / 时长控制 / 单镜上限 / 默认视频模型与分辨率 / 脚本来源与集数范围 / 世界设定 / 画风参考。
- 剧本解析是**确定性切分**（按句号/问号/感叹号/分号/换行切镜，每 4 镜一场），不依赖真实 LLM；提示词自动注入风格、比例、世界设定。
- 镜头生成复用统一任务系统：任务写 `project_type=drama`、`project_id`，`params.drama_shot_id`；任务成功后由 `tasks._succeed_task` 钩子自动写 `drama_shot_versions` 并设为选用，失败自动把镜头置为 failed。
- 时间线只收「已选用版本」的镜头，按 `sort_order` 排序；导出用 ffmpeg concat + H.264/AAC 重编码，产出 `/static/uploads/derived/drama/...mp4` 并写 `drama_exports`。
- 流水线是**简化状态机**：start 会同步执行剧本解析并停在 `awaiting_review`（auto_gate），approve 放行到 `shot_video`，cancel 取消；不是 Celery DAG。
- 预估按默认视频模型的单价 × 待生成镜头数给出，返回当前积分余额。

### M4 前端

- 项目列表：`pages/my-dramas.vue`（搜索、卡片、状态、集数/镜数/成片/导出统计、新建弹窗、删除）
- 新建弹窗：风格 / 比例 / 时长控制 / 单镜上限 / 视频模型与分辨率 / 脚本粘贴或 TXT 上传 / 集数范围 / 世界设定 / 画风参考
- 工作台：`pages/drama/[id].vue`，单页标签式（`?step=workbench|script|assets|storyboard|production|timeline`）
  - 四步卡片（剧本 / 资产 / 分镜 / 制作）显示状态、统计与入口
  - 剧本：导入并解析、分集列表、正文编辑、单集审阅
  - 资产：角色 / 道具 / 场景三 Tab，新增、上传形象图、删除
  - 分镜：分集切换、场景/镜头列表、提示词与时长编辑、插入/删除镜头、确认本集分镜
  - 制作：逐镜生成 / 一键生成待生成镜头（最多 5 个）、任务轮询、视频预览、多版本选用
  - 时间线：组装、预览播放器、上一镜/下一镜、导出、导出记录下载
- 顶部导航新增「一键成片」入口。

> 与方案路由的差异：方案要求 `/drama/:id/script|asset-setting|storyboard|shot-production|timeline-preview` 五个子页，本轮用同一页面的标签实现（`?step=`），功能等价、后续可拆路由。

### M4 验收

```powershell
# 后端（项目 / 剧本解析 / 分镜 / 镜头生成 / 时间线 / 导出 / 流水线）
E:\project\api\.venv\Scripts\python.exe -m pytest E:\project\api\tests -q   # 43 passed

# M4 前端
node E:\project\web\scripts\e2e-m1.mjs m4

# 全量
node E:\project\web\scripts\e2e-m1.mjs all
```

`tests/test_m4_drama.py` 覆盖：项目创建 / 剧本分集 / 解析分镜 / 资产与形象图 / 分镜确认 / 镜头生成回写版本 / 时间线组装 / 导出文件 / 流水线 start-approve-cancel / 预估。
`scripts/e2e-m4.mjs`（11 项）：新建项目 → 解析 → 分镜确认 → 生成镜头 → 时间线 → 导出 → 列表回显；截图 `m4-workbench.png`、`m4-production.png`、`m4-timeline.png`。

### M4 未接入（下一批）

| 缺口 | 说明 |
| --- | --- |
| 真实 LLM 解析 | 分集 / 场间衔接 / 资产提取 / 分镜设计目前是确定性切分，未调用 LLM；接真实推理模型后替换 `parse_episode` |
| Celery DAG / 卡点 / 单点重试 | 目前是同步简化状态机；`drama_pipeline_steps` 已建表，完整编排与断点续跑未接 |
| 资产变体 / 补充图 / 反打图 / 音色 | 只做资产主形象；`drama_asset_variants`、`drama_asset_supplements`、`drama_voices` 未接 |
| 时间线增强 | 无 BGM 混音、字幕、拖拽重排、转场；导出只 concat |
| 项目级批量与成本控制 | 一键成片总预估区间 / 单步重试 / 并发池 / 中止取消未完整实现 |
| 工作台子路由 | 五个子页面目前合并到一个标签页，后续拆 `/drama/:id/script` 等 |

## M5：我的转绘（核心闭环完成，简化理解/生成）

M5 目标（README §2.2）：**首页、项目台五步、资产替换、分镜反推、去字幕、预设导入导出**，把短剧原片重绘成新人物/新场景。
本轮先跑通「上传 → 提取资产 → 替换 → 反推分镜 → 生成重绘 → 去字幕」同步闭环；真实视频理解、2GB 分片上传、预设导入、截帧/批量导出见「M5 未接入」。

### M5 接口（前缀 /api/v1/redraw-studio）

| 能力 | 接口 |
| --- | --- |
| 项目 | `GET/POST /projects`、`GET/PATCH/DELETE /projects/{id}`、`GET /stats`、`GET /projects/{id}/preset` |
| 原片上传 | `POST /upload/video`（单文件直传；分片 init/part/complete 未接） |
| 剧集 | `GET/POST /projects/{id}/episodes`、`PATCH/DELETE /episodes/{id}` |
| 资产提取 | `POST /episodes/{eid}/extract-assets`、`GET /episodes/{eid}/extract-status` |
| 资产 | `GET/POST /episodes/{eid}/assets`、`PATCH/DELETE /assets/{aid}`、`POST /assets/{aid}/replace`、`GET /assets/{aid}/generate-history` |
| 音色 | `GET/POST /voices`（内置 4 个 mock 音色 + 用户上传记录） |
| 分镜 | `POST /episodes/{eid}/storyboard/infer-segment`、`GET /episodes/{eid}/storyboard`、`POST /episodes/{eid}/storyboard/segments`、`PATCH/DELETE /segments/{sid}`、`PUT /segments/{sid}/{prompt,refs,video-settings,source-video}`、`POST /segments/{sid}/sort` |
| 生成 | `POST /segments/{sid}/generate`、`GET /segments/{sid}/generate/status`、`POST /segments/{sid}/generate/cancel` |
| 原片处理 | `POST /segments/{sid}/subtitle-erase`、`POST /segments/{sid}/enhance`（复用 M3 ffmpeg） |

**实现语义**：

- 资产提取是**确定性 mock**：固定生成「主角 / 关键道具 / 主场景」三条资产，形象图取 mock 图；真实视频理解模型接入后替换 `extract_assets`。
- 分镜反推用 `ffprobe` 读原片时长，按 3 秒切段（上限 60 段），提示词自动带时间区间、场景/角色名与「保持原片动作运镜」约束；不调用 LLM。
- 分镜生成复用统一任务系统：`project_type=redraw`、`params.redraw_segment_id`；成功后 `redraw_segment_videos` 写新版本并设为当前，分镜置 done，全部分镜完成时项目置 done。
- 资产替换支持「提示词生成 mock 替换图」或上传参考图；角色可绑定音色库。
- 去字幕 / 超清直接用 M3 的 ffmpeg，处理结果回写到该剧集的源视频，后续分镜引用新源。
- 首页统计为项目 / 剧集 / 分镜 / 制作中 / 已完成。

### M5 前端

- 首页：`pages/my-redraw/index.vue`
  - Hero（标题 / 简介 / 「开始重绘」/ 原片 vs 重绘对比卡）、5 项统计条、最近项目搜索/新建/继续/删除。
- 项目台：`pages/my-redraw/[id].vue`
  - ① 剧集原片：剧集列表、上传 MP4/MOV/AVI、源视频播放、提取资产、反推分镜、删除剧集、去字幕/超清。
  - ② 资产替换：角色/道具/场景/截帧 Tab；原图 vs 替换图对比；提示词生成或上传参考图替换；角色绑定音色；新增/删除资产。
  - ③ 分镜与生成：分镜时间区间、提示词编辑、上移/下移/删除、插入空白分镜、单镜生成、批量生成待生成、生成视频预览、单镜去字幕/超清。
  - 顶部三步标签 + 四步流程状态。

### M5 验收

```powershell
# 后端（项目 / 剧集 / 资产 / 替换 / 分镜 / 生成 / 去字幕）
E:\project\api\.venv\Scripts\python.exe -m pytest E:\project\api\tests -q   # 43 passed

# M5 前端
node E:\project\web\scripts\e2e-m1.mjs m5

# 全量
node E:\project\web\scripts\e2e-m1.mjs all
```

`tests/test_m5_redraw.py` 覆盖：项目/剧集/统计、原片上传、资产提取与替换、音色库、分镜反推与提示词、分镜生成回写版本、ffmpeg 去字幕回写源视频。
`scripts/e2e-m5.mjs`（11 项）：首页 → 新建项目 → 上传原片 → 创建剧集 → 提取资产 → 替换 → 反推分镜 → 生成重绘 → 统计 → 列表回显；截图 `m5-home.png`、`m5-episode.png`、`m5-assets.png`、`m5-storyboard.png`。

### M5 未接入（下一批）

| 缺口 | 说明 |
| --- | --- |
| 真实视频理解 | 资产提取、分镜反推提示词是确定性 mock；接 `ark-video-understanding` 后替换 `extract_assets` / `infer_segments` |
| 2GB 分片上传 | 当前单文件直传；方案要求 init/part/complete + 断点续传 |
| 截帧资产 | 首帧/尾帧/当前帧生成截帧资产未接 |
| 预设导入 | 只提供 `GET /projects/{id}/preset` 导出；导入 begin/segments/status 未接 |
| 批量导出 | 分镜批量下载、整集导出、封面选择未接 |
| 框选去字幕 | 当前只做底部条带智能去字幕；画布框选多区域未接 |

## 关键约定（实现时定下的语义）

- **账本不变式**：`SUM(credit_grants.remaining_points) == credit_accounts.available_points == SUM(credit_ledger.points)`。
  一次成功任务的流水是 `freeze(-n) → unfreeze(+n) → consume(-a)`，净额 `-a`；失败是 `refund(+n)`。
- **扣减优先级**：赠送 → 订阅 → 充值，同类先到期先扣，全部在 `SELECT ... FOR UPDATE` 事务内完成。
- **计价加项**：`addons[dim] = {from, unit_points}` 解释为「从第 from 个单位起每单位加价」，
  `from=0` 与 `from=1` 等价；维度传了但不在系数表里直接报 44002，不静默兜底。
- **订单类型**：`orders.order_type` 取 `subscribe` / `credit_pack`（与 schema 注释一致），
  商品表 `products.type` 是 `subscription` / `credit_pack`，下单时做映射。
- **自定义充值**：1 元 = 20 积分，即 1 分 = 0.2 积分（代码常量 `POINTS_PER_FEN`）。
- **错误码扩展**：43004 待支付订单拦截、43005 回调金额不符。

## 本地 Redis 版本要求

Celery 5.7 / kombu 5.7 的队列绑定脚本用了 `ZADD ... GT`，**Redis 必须 >= 6.2**。
本地开发用 `E:\tools\redis8`（Redis 8.12.2 Windows 构建）；旧的 `E:\tools\redis`（5.0.14）会让 Worker 启动时报 `ERR syntax error`。
部署用 `redis:7-alpine`，无此问题。

## 已修（2026-12-12）

- `system_configs.points_per_fen` 由 0.05 改为 0.2（与「1 元 = 20 积分」和 `products` 实际比例一致）。
- `seed.sql` 补 `audio_upload` 节点，画布节点类型由 12 种变为 13 种，与文档一致。
- `credit_accounts` 主键由 `user_id` 改为 `(space_id, user_id)`，D4 预留不再需要二期改主键。

### 第二批（2026-12-12，M1 前端验收后）

- 生成接口接收 `reference_asset_ids` / `first_frame_asset_id`：校验素材归属、类型、重复，地址随参数一起交给模型；首帧计入参考图数量，网关按 `supports_first_frame` 拦截。
- 上传接口用文件头解析回传 `width` / `height` / `format`（不引入 Pillow），合规校验不再依赖浏览器读尺寸。
- Seedance 合规校验的请求与响应项都带 `asset_id`；素材下载的 `filename` 补上扩展名。
- 后台新增 `GET /admin/providers`；PATCH 改成只含可变字段的入参；计价 PATCH 显式 `null` 可清空 `max_points` / `cost_formula` / `effective_from` / `effective_to`，不可空字段传 `null` 报 400；计价接口接受生效 / 失效时间。
- `seed.sql` 补齐 7 个模型缺失的计价维度（`aspect_ratio` / `resolution` / `size`），并加了「系数表必须覆盖能力声明」的一致性回归测试。
- 验收脚本修掉一个竞态：新建模型后原来等「页面出现 model_key」（成功提示条会先到），改成等表格行里真的出现该 `model_key`，否则下一步点「编辑」会偶发找不到按钮。

### 第三批（2026-12-12，M2 前端验收）

- `e2e-m2.mjs` 的选择器全部多转义了一层（`\"` → 应为 `\\"`），浏览器端拿到的是非法 JS，套餐页第一步必然超时；同时换绑验证码的 `/\d{6}/` 被 Node 字符串吞成 `/d{6}/`，永远取不到验证码。两处已修，M2 脚本从 0 项通过变为 23/23。
- 后台接口测试会改 `admin_users` 口令且不还原，跑完 `pytest` 后本地后台就登不进去；改为登录后立刻还原原 hash。
- E2E 后台口令默认读本地 `.env` 的 `ADMIN_DEV_PASSWORD`（`E2E_ADMIN_PWD` 仍可覆盖），并给超时诊断补了 URL、testid 列表、页面文本与 token 状态。
- 积分流水：补 `expire`（过期清空）类型、到账按备注细分「订阅 / 充值 / 赠送」，新增「关联订单 / 任务」列；订单列表补「支付方式 / 支付时间」列。
- 支付弹窗补支付倒计时与「已支付发放 N 积分 / 开通订阅」成功文案；个人中心补登录方式与「积分明细 / 充值订阅」快捷入口。
- M2 后端补 2 组回归用例：套餐 / 积分包列表 + 订单生命周期（pending → closed），订阅取消 + 积分来源分布。
- 修复：API / Nuxt dev server 进程退出后按 README 的方式重启即可，无代码改动。

### 第四批（2026-12-12，M3 我的画布）

- 新增 `api/app/modules/canvas/`：项目 / 画布 / 版本 / 编辑锁 / 画布内生成 / 生成历史 / 资产 / 上传接口；`canvas_projects`、`canvases`、`canvas_versions`、`canvas_node_types` 补 ORM 映射。
- 新增 `tests/test_m3_canvas.py`（4 组）：项目/画布 CRUD + 乐观锁 + 版本回滚、图校验、编辑锁、画布内生成与历史/资产。
- 新增 `web/composables/useCanvas.ts` 与 `pages/my-canvas/*`：项目列表 + 编辑器；顶部导航加「画布」。
- 编辑器实现节点拖拽 / 平移缩放 / 点击端口连线 + 类型校验 / 撤销重做 / 自动保存 + 手动版本 / 冲突提示 / 编辑锁遮罩 / 历史资产与我的资产侧栏 / 版本抽屉。
- 新增 `scripts/e2e-m3.mjs`（16 项）：新建项目 → 编辑器 → 文本节点 → 图文连线 → 用上游文本生成图片 → 版本快照 → 刷新还原 → 搜索 / 删除。
- 列表与编辑器节点位置改为「在已有节点右侧顺排」，避免新节点互相遮挡。
- 画布 E2E 结束时删除自建项目，减少对开发库的污染。

### 第五批（2026-12-12，公开落地页）

- 新增公开落地页 `web/pages/index.vue`：按参考站 https://www.zhijitv.cn/ 1:1 复刻首屏（背景视频、遮罩、100px 标题、导航、幽灵按钮、公司名），**未登录可浏览**。
- 新增 `web/components/AuthModal.vue`：参考站同款 720px 登录弹窗（手机号验证码 / 推荐码 / 记住我 / 登录即注册 / 微信扫码占位）；mock 验证码显示并自动填入。
- 原工作台从 `/` 迁到 `/workspace`；应用内导航、品牌 Logo、登录 / 注册后的跳转全部改到新路由。
- 登录 / 注册页支持 `?redirect=`，auth 中间件会带来源路径；未登录访问受保护页登录后回到原页。
- 品牌统一为「躬行元跞」：全局标题、登录 / 注册页文案、应用内 Logo 换为参考站 `logo_full_left.png`。
- 落地页资源（Logo / favicon / 22MB 背景视频 / 微信扫码占位图）落到 `web/public/landing/`，不依赖参考站外链。
- 新增 `scripts/e2e-landing.mjs`（13 项）：未登录访问首页不被强制登录 → 标题 / 导航 / CTA → 登录弹窗打开 / 关闭 → 短信登录 → 登录后 CTA 变「进入工作台」→ 受保护页跳登录并记住来源。（第八批已改为 12 项密码登录流程）
- 「我的转绘」「一键成片」导航入口补了占位页，避免落地页点进 404。

### 第六批（2026-12-12，M3 工具集）

- 后端新增 `canvas/imaging.py`（Pillow）：裁剪 / 宫格切分 / 标注 / 高清放大 / 扩图 / 抠图 / 擦除 / 重绘 / 720 全景；产出写 `static/uploads/derived/` 并登记为 `source=derived` 素材。接口 `POST /canvas-studio/image/process`。
- 后端新增 `canvas/media.py`（ffmpeg）：视频增强（2x/4x lanczos）/ 去字幕（底部条带模糊）/ 片段重拍（轻微推近重编码）；接口 `POST /canvas-studio/video/{operation}`。
- 画布内生成从 image/video 扩到 **voice / music / text**：mock 网关按 `output_type` 返回音频 / 文本占位素材；新增 `audio-1.mp3`、`text-1.txt`；`/generate/{voice,music,text}` 走统一任务与积分扣减。
- 资产库：`asset_folders`（最多 3 级）/ `asset_tags` / `asset_tag_relations` 落地；接口支持文件夹、标签、按文件夹/标签筛选、单素材归档、批量入库。
- 前端：图片节点「图像处理」弹窗（9 种操作 + 结果预览 + 应用）、视频节点增强/去字幕/重拍、语音/音乐/AI 文本节点、我的资产文件夹/标签筛选 + 勾选批量入库 + 单素材归档。
- 编辑器：小地图、整理画布（按连线深度自动布局）、快捷键面板（`?`）。
- 依赖：API venv 增加 **Pillow 13.0.0**（`pyproject.toml` / `requirements.txt` 已记录）。
- 新增测试：`tests/test_m3_tools.py`（3 组）与 `tests/test_m3_assets.py`（1 组）；M3 前端脚本扩到 29 项。

### 第七批（2026-12-12，M4 一键成片）

- 新增 `api/app/modules/drama/`：项目 / 剧本导入与解析 / 分集审阅 / 资产 CRUD / 分镜与镜头 / 镜头生成 / 时间线 / ffmpeg 导出 / 简化流水线；补 `drama_*` 共 10 张表的 ORM 映射。
- 统一任务系统加 `drama` 钩子：任务成功自动写 `drama_shot_versions` 并设为选用；失败把镜头置 failed。
- 新增 `web/pages/my-dramas.vue`（项目列表 + 创建弹窗）与 `web/pages/drama/[id].vue`（工作台 + 5 个标签页）；顶部导航加「一键成片」。
- 新增 `web/composables/useDrama.ts`：项目 / 剧本 / 资产 / 分镜 / 镜头 / 时间线 / 导出 / 流水线接口封装。
- 新增 `tests/test_m4_drama.py`（3 组）与 `scripts/e2e-m4.mjs`（11 项）。
- 修复：`get_storyboard` 对已生成镜头重复序列化版本导致 500（把已序列化的 dict 再当 ORM 对象）；补了回归断言。

### 第八批（2026-12-12，暂时关闭落地页登录弹窗）

- 反馈：未登录点「我的画布」弹的是短信登录弹窗，不是密码登录页。
- 处理：`pages/index.vue` 加开关 `authModalEnabled = false`；未登录点导航 / 「登录 / 注册」/「开始创作」全部跳 `/login?redirect=...`，使用现有密码登录 / 验证码登录页；`AuthModal.vue` 保留，改回 `true` 即可恢复弹窗。
- 登录页补 `data-testid`（`login-phone` / `login-password` / `login-submit`），落地页验收脚本改为密码登录流程，从 13 项调整为 12 项。

### 第九批（2026-12-12，画布交互对齐 LibTV）

- 参考 LibTV 的无限画布交互（双击空白加节点、端口拖线、拖文件入画布、右键菜单、快捷键），重做画布编辑器交互层。
- 拖拽连线：端口 `pointerdown` 拖出实时虚线；输入端口/节点主体命中即连；拖到空白弹出按 `data_type` 过滤的节点选择器，选中后**自动连线**；保留点击端口连线作为备用。
- 双击空白 / `Tab`：在指针位置或视口中心打开节点选择器（搜索框 + 14 种节点）。
- 右键菜单：空白（添加节点 / 上传素材 / 整理 / 适应）与节点（副本含连线 / 复制 / 图像处理 / 删除）。
- 拖文件进画布：图片 / 视频 / 音频上传后按落点生成上传节点；`Ctrl+C/V/D` 复制粘贴与副本；小地图可拖动平移；缩放下限 20%。
- 拖线时兼容端口高亮（绿点）；快捷键面板补齐 LibTV 式操作说明。
- E2E 增加：拖拽连线、双击加节点、右键菜单、拖线到空白按类型过滤、拖文件自动建节点；M3 从 29 项扩到 35 项。
- 仍未做：框选多选、分组、连线吸附对齐、多选拖动、LOD/大图性能优化。

### 第十批（2026-12-12，节点 UI 对齐 LibTV 截图）

- 按用户提供的 LibTV 截图重做节点视觉：
  - 标题移到卡片外（图标 + 「文本节点 1 / 图片节点 1」+ 右侧字数 / 尺寸 / 分辨率），删除按钮 hover 才出现。
  - 节点卡片改为深色 `#171718` + 细边框 + 10px 圆角；空状态用大图标占位（图片 / 视频 / 音频波形 / 文本骨架），文本节点空态显示「尝试：自己编写内容 / 文生视频 / 提示词扩写 / 文字生音乐」。
  - 端口改成卡片左右两侧的圆形「+」按钮，拖线时兼容端口绿点高亮。
  - 选中生成类节点后，卡片下方浮出 LibTV 式 composer：`＋ 参考`、提示词、模型 / 尺寸 / 时长 / max_tokens、预估积分、圆形「↑」发送按钮；图片/视频的「图像处理 / 增强 / 去字幕 / 重拍」保留在卡片底部。
  - 画布背景改为近黑点阵，连线改为细灰蓝曲线，hover 才显示删除。
- 同时修复：节点端口此前把输入/输出方向都渲染再用 `v-show` 隐藏，导致图片节点多 handle 时取到隐藏的 out 端口、拖线失效；改为只渲染对应方向。
- E2E 增加 `m3-canvas-text-node.png` 截图；交互与断言全部保持通过。
- 用户反馈：这版节点 UI 作为「待优化」保留，后续再继续对齐 LibTV（框选多选 / 分组 / 连线吸附等）。

### 第十一批（2026-12-12，M5 我的转绘）

- 新增 `api/app/modules/redraw/`：项目 / 剧集 / 资产提取与替换 / 分镜反推 / 分镜生成 / 去字幕超清 / 音色库 / 预设导出；补 `redraw_*` 6 张表 ORM。
- 统一任务系统加 `redraw` 钩子：成功后写 `redraw_segment_videos` 当前版本、分镜置 done、项目统计刷新。
- 新增 `web/pages/my-redraw/index.vue`（Hero / 统计 / 项目列表 / 新建）与 `web/pages/my-redraw/[id].vue`（剧集 / 资产替换 / 分镜生成三步）；
- 新增 `web/composables/useRedraw.ts`；导航「我的转绘」从占位页换成真实入口。
- 修复 M3 视频去字幕：底部条带裁切高度取偶数、boxblur 半径上限 8、overlay 用 `main_h` 计算位置，小尺寸 mock 视频不再 ffmpeg 失败。
- 新增 `tests/test_m5_redraw.py`（2 组）与 `scripts/e2e-m5.mjs`（11 项）。

### 第十二批（2026-12-19，画布流光与 @ 素材引用）

- 画布连线增加动态流光（`edge-flow`）+ 目标端点光点，保留原有连线选中/删除。
- `incomingAssets` 支持按 handle 识别输入类型与 asset_id，视频节点能读取上游图片；`in_first_frame` / `in_last_frame` 自动作为首帧/尾帧，不再只依赖复选框。
- composer 增加已读取输入图缩略图；新增 `@ 引用` 按钮与 `@` 触发选择器，可选画布内图片节点或素材库图片；引用写入节点 `mention_refs`，生成时合并进 `reference_asset_ids`。
- E2E 增加：图片接入视频参考、composer 读取输入图、@ 引用素材写入提示词；截图 `m3-mention.png`。

## 已知问题与待办

| # | 问题 | 影响 | 处理 |
| --- | --- | --- | --- |
| 4 | `admin_users` 密码是占位 hash | 后台无法登录 | 已提供 `scripts/set-admin-password.py`；上线前按 §7.4-3 走正式流程 |
| 5 | `model_pricing.cost_fen` 是示例值 | 毛利核算失真 | 用真实调用校准（§7.4-2） |
| 6 | 表结构以 `db/schema.sql` 为准，ORM 只做映射；Alembic 尚未接入 | 后续改表缺少迁移链路 | M1 补 Alembic 基线 |
| 7 | 微信 Native / 支付宝当面付 / 短信 / 真实模型适配器是接口桩 | 拿到凭证前无法真联调 | 凭证齐了按 `payment/real.py`、`gateway/service.py` 的 TODO 接 |
| 8 | 微信扫码登录未接（`/auth/capabilities` 返回 `wechat_login: false`） | 落地页弹窗右侧是占位二维码，扫码不能登录 | 凭证与开放平台配置齐了按 `auth` 的微信流程接 |
| 9 | 参考视频与尾帧（`supports_reference_video`、`supports_first_last_frame`）只停在能力声明，没有入参 | 画布与工坊的进阶视频玩法落不了地 | 首帧已在 M3 接入；参考视频 / 尾帧留 M4 补 `reference_video_asset_ids`、`last_frame_asset_id` |
| 10 | 上传素材落本地磁盘 `/static/uploads/`，没有对象存储与生命周期 | 多实例部署会丢素材、无法 CDN 分发 | 接 COS / S3，下载改签发限时签名 URL（`expires_at` 目前恒为 `null`） |
| 11 | 后台模型 / 计价列表没有分页 | 数据量大时后台会变慢 | 后续补分页参数（订单与画布项目列表已有分页） |
| 12 | `pytest` 与前端验收脚本直连开发库，测试数据会堆进开发库 | 开发库越来越脏，模型 / 用户列表混进测试数据 | M4 给测试单独库或加清理夹具；后台口令被测试改写的问题 M2 已修（结束后还原），画布 E2E 已自删项目；数据本身仍需手工清理（2026-12-12 曾清空一次，备份在 `E:\tools\tmp-verify\`） |
| 13 | M2 未做自动续费、发票与自助退款 | 订阅到期需重新下单；退款仍靠后台人工 | 按计划 §2.6.3 留到后台二期，支付渠道接真实凭证后一起做 |
| 14 | M3 图像处理的重绘 / 抠图 / 扩图是 Pillow 本地近似实现 | 效果不如 AI，只适合演示 | 接真实图像模型后替换 `imaging.py` 中对应操作 |
| 15 | M3 画布缺框选多选 / 分组 / 小地图点击定位 / 节点多版本 | 复杂画布体验弱于参考站 | 画布体验增强与 WebSocket + CRDT 留二期 |
| 16 | 落地页背景视频 22MB 直接放 `web/public/landing/` | 仓库 / 镜像体积变大，弱网首屏慢 | 上线前挪到对象存储 + CDN，`<video>` 改外链并加 poster |
| 17 | M4 剧本解析是确定性切分，不是真实 LLM | 分镜质量与真实剧本理解有限 | 接真实推理模型后替换 `drama/service.py` 的 `parse_episode` |
| 18 | M4 流水线是同步简化状态机 | 没有 Celery DAG、断点续跑、单点重试、失败退避 | 按方案 §2.5.4 补 `drama_pipeline_steps` 编排器与 Worker 任务 |
| 19 | M4 资产只有主形象 / 时间线只做 concat | 变体、音色、BGM、字幕、转场、拖拽重排都没有 | 下一批按「M4 未接入」补齐 |
| 20 | **数据加密方案缺失**：手机号 / 微信标识 / 支付回调原文明文落库，密钥靠 `.env` + 磁盘私钥，日志未统一脱敏，存储与备份未加密 | 拖库、备份泄露或日志泄露会暴露用户 PII 与商户密钥 | 不阻塞初版；**接真实支付/模型前必须补 P0**，见下节「安全与数据加密待办」 |

## 安全与数据加密待办（P0，接真实支付前必须补）

> 记录时间：2026-12-12。方案 [§3.8 鉴权与安全](<E:/工作方案/README.md#L803>) 和 [§5.6 上线清单](<E:/工作方案/README.md#L1181>) 已覆盖认证、支付验签、幂等、审计、HTTPS、备份，但**没有独立的数据加密设计**。当前按「先完成初版」继续，真实支付/模型接入前先补下面这些。

**已具备（不要重复造）**
- 密码 bcrypt、refresh token 只存 SHA-256 hash、JWT access token。
- 支付回调验签 + `(channel, transaction_id)` 幂等 + 兜底查单设计；后台独立 token / RBAC / 审计。
- Nginx/CLB TLS 终止、HTTPS + HSTS、每日全量 + binlog、COS 版本控制已写进方案与上线清单。

**P0（真实支付/模型上线前必须完成）**
1. **PII 字段加密 + 盲索引**：`users.phone`、微信 openid/unionid、登录 IP/UA、`sms_codes`；AES-256-GCM 加密列 + HMAC-SHA256 盲索引用于查询/唯一约束 + 展示脱敏（`138****0000`）。迁移采用「新增列 → 双写 → 回填 → 切读 → 删旧列」。
2. **密钥管理**：新增 `app/core/crypto.py` 与 `secrets/` 目录并加入 `.gitignore`；生产用 KMS/Vault 或云密钥管理，支持密钥版本与轮换；启动时校验生产环境禁止默认 `JWT_SECRET`、禁止 mock 支付。
3. **支付数据最小化**：`payment_notifications.raw` / `order_payments.raw_payload` 加密存储或只保留必要字段；日志禁止打印完整回调、Authorization、商户私钥、API v3 key。
4. **统一日志脱敏**：手机号、token、支付回调、模型请求/响应、用户提示词中的 PII 统一打码；登录/支付/鉴权日志禁止记录请求体。
5. **传输与响应头**：生产 Nginx TLS 配置 + HSTS + CSP + X-Content-Type-Options 等安全头；`deploy/nginx.conf` 当前只有 80，需要补 443 模板。
6. **私有对象存储**：`/static/uploads/` 改私有 COS/OSS + 预签名 URL + 服务端加密；用户原片、转绘素材、生成结果不能公开可猜。
7. **静态加密与备份**：RDS TDE/磁盘加密、备份文件加密、Redis TLS/密码；恢复演练与访问审计。

**P1（上线前尽量补）**
- 前端 token 从 `localStorage` 迁到 HttpOnly + Secure + SameSite Cookie（或至少补 CSP 防 XSS）。
- 账号注销 / 数据删除 / 导出 / 保留期限；与《隐私政策》逐项对齐。
- 后台 MFA + IP 白名单；支付/改价/补单审计复核。
- 依赖漏洞扫描、SAST、渗透测试；内容与提示词 PII 检测。

**触发条件**：继续用 mock 支付/mock 模型时可以先不动；一旦把 `PAYMENT_PROVIDER` 或 `GATEWAY_PROVIDER` 改成 real，P0 必须先完成。

## 团队命名规范（业务层拼音，进行中）

- 业务同学英文弱，业务层局部变量/内部函数统一用拼音；接口、数据库、JSON、框架符号保持英文，避免破坏契约。
- 规范与术语表见 [docs/团队命名规范.md](docs/团队命名规范.md)。
- 已完成：`credits/pricing.py`（7 passed）、`billing/service.py`（M2 E2E 23/23）、`tasks/service.py`（M3 36/36、M4 12/12）、`redraw/service.py`（M5 E2E 12/12）、`drama/service.py`（M4 E2E 12/12）、`canvas/service.py`（M3 E2E 36/36）；变量统一 PascalCase 拼音，公开参数/数据库/JSON 字段未动。
- 迁移方式：一次一个模块，只改局部变量/内部函数，跑相关测试；不搞全仓库正则替换。下一步前端页面 → 后台页面。

## 软著申请（2026 新规，暂缓）

- 2026-03-15 起新版申请表要求承诺「**未使用 AI 开发编写代码、撰写文档或生成登记申请材料**」，并增加 500–1300 字功能描述、经办人实名/手抄承诺、失信惩戒；审查做功能—代码—文档交叉核验与 AIGC 识别。
- 当前仓库的代码与文档由 AI 生成/辅助生成，按现状**不能诚实签署该承诺**，因此**不建议直接提交软著申请**，也不要做“洗稿/伪造开发日志”之类操作。
- 完整自查（五项 AI 痕迹、量化指标、风险与路线）见 [docs/软著代码自查.md](docs/软著代码自查.md)。
- 一份按真实情况整理的审阅版材料（说明书草案 + 60 页源码抽取 + AI 风险说明）见 [docs/软著审阅版-2026/README.md](docs/软著审阅版-2026/README.md)；该版**不能直接提交**。
- 不阻塞初版：继续按计划做功能；初版冻结后，若确需软著，走「人工重写核心 + Git/评审/测试/上线留痕」路线，或先向中国版权保护中心（010-61090099）书面确认 AI 辅助口径。

## 部署

```bash
cd deploy
docker compose up -d --build
```

MySQL 首次启动会自动执行 `db/schema.sql` + `db/seed.sql`。云厂商无关：换云只改 `.env` 与 nginx 证书。

API / Worker 镜像已安装 **ffmpeg**（视频后处理）并通过 pip 安装 **Pillow**（图像处理）；本地开发要求 `ffmpeg` 在 PATH 里。
