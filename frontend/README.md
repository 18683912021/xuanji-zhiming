# 命盘说-万象有解 · 前端

PC、H5 和微信小程序共用 uni-app Vue 3、TypeScript 和 Vite 工程。PC 与 H5 使用同一份 Web 构建，桌面断点展开首页双栏、常用工具、排盘工作区和会话侧栏。H5 和小程序共用移动布局、页面内容和业务逻辑。

| 目录 | 内容 |
| --- | --- |
| `apps/client/src/pages` | 首页、探索、今日、AI、个人中心、排盘、占卜、社交和权益九组路由 |
| `apps/client/src/features` | 领域逻辑、API 数据转换、前端计算与示例资料 |
| `apps/client/src/components` | 导航、页面外壳、表单控件和横滑数据表 |
| `apps/client/src/shared` | 统一 API、会话、SSE、路由、存储与日期工具 |
| `packages/theme` | 三端共用的紫曜 V2 颜色和字体 |
| `apps/client/src/static` | 页面实际加载的首页背景、登录和注册背景、鎏金图标 |

## 启动和构建

先在 [后端目录](../backend/README.md) 启动 API 和 MySQL，再在前端目录运行。

```sh
pnpm install --frozen-lockfile
pnpm dev
pnpm typecheck
pnpm build
```

- Web 预览使用 Vite 打印的地址。桌面与手机宽度分别显示 PC 和 H5 布局。生产产物在 `apps/client/dist/build/h5/`。
- 小程序上传使用 `pnpm build:mp-weixin` 生成的 `apps/client/dist/build/mp-weixin/`，在微信开发者工具中导入该目录。持续开发使用 `pnpm dev:mp-weixin` 和 `apps/client/dist/dev/mp-weixin/`。
- 本地小程序在 `apps/client/.env.local` 中设置 `WECHAT_APP_ID`，发布构建也可以通过进程环境变量提供。构建将它写入小程序产物的 `project.config.json`。省略该配置时可以用微信开发者工具的游客模式。
- 一级导航为首页、命盘、探索、我的。页面入口由 `pages.json` 注册，各业务组通过 `view` 选择录入、详情或历史等页面。Web 的登录、注册和塔罗问事分别使用 `/login`、`/register` 和 `/divination?view=tarot`，旧版带 `#` 的链接会自动转到新地址。小程序保留由 `pages.json` 注册的原生路径。
- 首页和探索共用爱情、事业、人际、选择、自我探索、今日指引入口。需要出生资料的功能优先载入默认档案。合盘需要第二份档案，缺少档案时可以直接进入添加流程。

## 当前联调范围

| 模块 | 数据来源 |
| --- | --- |
| 账号、档案与记录 | 小程序首次打开时使用微信自动登录，新账号由服务端分配用户名。绑定邮箱后，PC 和 H5 可用邮箱验证码登录同一账号。各端也可以使用用户名或已验证的邮箱加密码登录。注册保留游客记录，登录已有账号可带入选定的游客体验。 |
| 核心体验 | 八字、塔罗牌阵和日签、六爻、问签、星骰、答案之书与梦境记录走真实 API。星座图鉴、农历和节气读后端，运势使用基础编辑内容。 |
| 西洋本命盘 | 根据出生时刻、时区、经纬度和宫制计算星体、宫头、上升点、天顶、相位与逆行。用户可以把持久化盘面带入 AI 占星对话。 |
| AI 与报告 | 云端角色通过 SSE 发消息，支持历史、新会话、引用、重试和停止。八字、星盘和回顾基础报告由体验快照生成并按账号保存。 |
| 专业排盘和社区 | 紫微、行运、西洋比较盘、已开放的进阶盘、合盘邀请、公开主页、关注、动态与私聊使用服务端接口。真人发现服从开放开关和用户参与授权。 |
| 商城 | 正式环境默认关闭样品目录。可由服务端开放只读目录，并用账号白名单开放本机模拟地址与订单。体验额度和星币使用服务端数据。 |

本地 PC 和 H5 通过 Vite 将同源 `/api` 代理至 `127.0.0.1:8000`。部署时由 Nginx 转发同源 `/api`。需独立演示本机数据时可以运行 `VITE_XUANJI_MODE=mock pnpm dev`。

小程序联调时为构建提供 `VITE_XUANJI_API_ORIGIN`，值为已在微信后台登记的 HTTPS API 域名。小程序使用服务端 Bearer 凭证及请求分块接口，Web 使用 Cookie。将 `VITE_XUANJI_PUBLIC_WEB_URL` 设置为对外 Web 的 HTTPS 站点根地址，分享海报的二维码使用该站点；省略时沿用 API 域名。微信登录和绑定需要在后端配置相同的 `WECHAT_APP_ID` 和对应的 `WECHAT_APP_SECRET`。AppSecret 只配置在后端。在「设置与隐私」可管理跨端登录账号和邮箱绑定。已绑定微信的用户还可以在小程序通过微信验证绑定邮箱或重设密码。 [uni.request 文档](https://uniapp.dcloud.net.cn/api/request/request.html) · [uni.login 文档](https://uniapp.dcloud.net.cn/api/plugins/login.html)

开发者工具可连接本机接口。真机的开发或体验预览未配置远程 HTTPS API 时，支持本机排盘、洗牌、抽牌、翻牌和图鉴体验，记录保存在当前设备。小程序包内的背景、报告封面、系统头像与牌面使用 JPG 或 PNG。用户上传的头像由后端提供，需要可访问的 HTTPS API。在 `frontend` 下运行以下命令可单独构建本机预览包，再在开发者工具导入 `apps/client/dist/preview/mp-weixin/`。

```sh
VITE_XUANJI_MODE=mock UNI_OUTPUT_DIR="$PWD/apps/client/dist/preview/mp-weixin" pnpm build:mp-weixin
```

[产品规划](../产品规划.md) · [技术架构与开发规划](../技术架构与开发规划.md) · [紫曜视觉体系 V2](../美术设计方向.md)

## 00.2 共享素材与样式

现网样板使用首页 `/`、探索 `/pages/explore/index`、塔罗 `/pages/divination/index?view=tarot`、八字 `/pages/charts/index?view=bazi`、登录 `/pages/login/index`。Web 使用同一套响应式组件，登录在 900 px 及以下使用竖图，其余场景在 767 px 及以下使用竖图。小程序全宽使用本地移动构图。

### 素材清单

Web 路径相对于 `apps/client/src/static/h5/`，微信主包路径相对于 `apps/client/src/static/mp-weixin/`。以下均为静态图。现有图的引入与压缩版本可从 Git 提交 `f688187` 追溯，仓库未记录更早的独立原图或授权出处。场景变体与绸纹统一登记在 [artwork.ts](apps/client/src/shared/artwork.ts)。

五位 AI 角色的头像、解梦的月下纸门和人格测验的折纸场景使用 ImageGen 绘制，裁切母图与功能图标原稿保存在[美术源文件](artwork/00.4)。六个报告主题统一从各端的 `report-covers/` 取图。H5 目录使用 144 像素方图，详情使用 384 像素方图，微信主包使用 112 像素方图。

| 功能及用途 | Web 横图／竖图 | 微信端文件 | 主视觉及关键显示区 | 缺图替代及引用 |
| --- | --- | --- | --- | --- |
| 首页首屏与同图雾层 | `home/hero-desktop-v02.webp` 1536×1024／`home/hero-mobile-v03.webp` 1024×1536 | `home.jpg` 520×780 | 桌面星仪居右、标题居左。手机星仪完整居中，标题和按钮位于星仪下方 | 夜紫渐变，标题与两项操作保留。`pages/home/index.vue` |
| 探索目录与主题 | `explore/desktop.webp` 1600×901／`explore/mobile.webp` 800×1200 | `explore.jpg` 480×720 | 星盘留在右侧，左侧和下方衰减供标题、搜索及结果 | 紫底与渐变，筛选和工具列表保留。`ExploreBackdrop.vue` |
| 塔罗牌桌、图鉴和回看背景 | `tarot/observatory.webp` 1536×1024／`tarot/observatory-mobile.webp` 692×1024 | `tarot/observatory.jpg` 386×570 | 金棕天文仪与案台作边缘框景，中部让给牌扇及详情 | 夜紫底，牌桌与结果面板保留。`TarotBackdrop.vue` |
| 八字运势、合盘与流盘 | `bazi/desktop.webp` 1600×901／`bazi/mobile.webp` 760×1140 | 命盘分包 `pages/charts/static/bazi.jpg` 760×1140 | 铜柱留在右侧，左侧和下方供选档案、排盘及依据 | 夜紫底和半透明阅读面板。`BaziBackdrop.vue` |
| 登录、注册与账号安全 | `auth/desktop.webp` 1672×941／`auth/mobile.webp` 900×1350 | `auth.jpg` 506×760 | 山门留在桌面左侧或移动上方，表单在桌面右侧或移动下方 | 深紫底、半透明表单底与金边。`AuthLayout.vue` |
| 探索卡片、档案浮层等场景的绸纹 | `explore/silk.webp` 544×544 | `silk.jpg` 360×360 | 低对比布纹填满面板，保留边缘高光和正文对比度 | 面板自身渐变。`ExploreDirectory.vue`、`BirthProfilePicker.vue` 等通过 `artwork.ts` 引用 |
| 结果卡和详情抽屉的哑光底纹 | `packages/theme/tokens.css` | 与 Web 共用 | CSS 重复渐变，允许任意宽高，文字与边缘状态分别呈现 | 纯紫底色。`ResultCardFrame.vue`、`DetailDialog.vue` |
| 导航、入口及功能图标 | `icons/*.png`，正方形透明底 | `icons/*.png`，正方形压缩版 | 符号居中，以实际按钮尺寸显示，保留统一鎏金光向 | 尺寸与可见标签保留。`AppIcon.vue` 以 `name` 或符号选择文件 |
| 塔罗牌背与 78 张牌面 | `frontend/assets/tarot/back.webp` 和 `faces/00.webp` 至 `faces/77.webp`，480×720 | 主包 `tarot/back.jpg` 220×330。占卜分包保留 196×294 的 78 张牌面，主包 `tarot/faces/` 的同编号缩略图供今日与历史记录读取。 | 牌框与牌面全幅可见，保留正逆位方向及牌名区 | 紫底金边与星标，结果仍显示牌名及正逆位。`tarotImage` 用 `backend/app/readings/tarot_catalog.json` 的索引匹配图片 |

### 组件、动效与构建

- `packages/theme/tokens.css` 提供 `--night`（`#100B1C`）、`--gold`（`#D6B66C`）、正文、次级文字、衬线标题和金属高光。`styles/base.css` 的 `.panel`、`.btn`、`.chip`、`.field`、`.notice` 和 `.brand-bar` 分别承载阅读面板、操作、筛选、输入、状态和品牌栏。正文与表单放在烟紫色表面上。选中时同时显示标签与边框，错误保留可读文字。
- `SceneImage` 使用浏览器的响应式图片选择，并保持场景自身的尺寸和紫底。路由切换等待页面代码，背景可以随后加载。`TarotCardArt` 保持 2:3 空间，牌扇在牌背尚未到达时已有可操作的牌框。Web 牌背从 482,828 B 压到 103,490 B，画布仍为 480×720。
- `useReducedMotion` 统一 Web 系统设置与站内偏好。塔罗先确定牌，再演出洗牌和翻牌；跳过只结束动效。六爻、问签和星骰当前直接展示真实操作状态。后续逐爻、出签和落骰只根据已录爻值、返回的签和骰面触发，跳过时沿用同一结果。
- 微信导航、通用插画、系统头像、运势参考图片和回看结果使用主包资源。牌桌、图鉴和每日翻牌使用占卜分包的清晰牌面，今日概览和历史记录使用主包的同编号牌面。真机可直接读取 JPG 与透明 PNG，网页继续加载 WebP 原图。 [uni-app 图片组件](https://uniapp.dcloud.net.cn/component/image?id=image) · [分包说明](https://uniapp.dcloud.net.cn/collocation/manifest?id=optimization-1)
- Web 的牌面与牌背 URL 带构建时生成的 `v` 参数。Vite 根据实际图片内容计算版本，替换其中一张并重建即可刷新整副牌的 URL。旧的无参数图片路径仍可访问。

### 00.2 验收数据

Chromium 对每个入口使用全新浏览器上下文。下表为响应实测的图片正文总字节，包含首屏及同次页面请求的图标、纹理和牌背。图鉴、翻牌和后续阅读加载的牌面随实际访问另计。

| 页面 | 390 px 请求数／字节 | 1440 px 请求数／字节 |
| --- | ---: | ---: |
| 首页 | 18／647,933 | 18／621,981 |
| 探索 | 19／644,141 | 19／670,961 |
| 塔罗 | 10／495,596 | 10／621,926 |
| 八字 | 10／370,271 | 10／406,611 |
| 登录 | 2／108,868 | 2／145,526 |

每个入口在 320、390、768、1024 和 1440 px 冷开只请求一种场景裁切。390 px 禁用图片时仍可进入页面，塔罗用相同的本机随机输入对比完整、跳过及减少动效三次流程，牌名、牌位、正逆位及进入解读一致。场景图片延迟时快速点击探索、塔罗，最终打开最后一次点击的塔罗页面。

| 微信包 | 改造前本地编译 B | 本次本地编译 B | 微信开发者工具预览 B |
| --- | ---: | ---: | ---: |
| 主包 | 2,096,094 | 1,872,446 | 1,891,513 |
| 命盘 | — | 125,854 | 132,451 |
| 占卜 | — | 70,460 | 81,314 |
| 关系与消息 | — | 29,541 | 31,595 |
| 权益与商城 | — | 20,426 | 21,479 |
| 合计 | 2,096,094 | 2,118,727 | 2,158,352 |

改造前开发者工具预览为 2,518,594 B，全部计入主包。本次使用相同编译器版本和开发者工具预览，主包距 2 MiB 还有 205,639 B。微信开发者工具模拟器逐一打开了五个样板，均可见本地场景图。复测可在 `frontend` 运行 `pnpm build:web`、`pnpm build:mp-weixin`，再用开发者工具 CLI 的 `preview --project <编译目录> --info-output <记录路径>` 查看预览包体积。真机回前台需要手机扫码验证。

累计到 06.1 的同口径复测主包为 2,085,406 B，距 2 MiB 还有 11,746 B。八字解读专用组件与占星图鉴代码随命盘分包加载。

## 01.2 多档案、默认档案与补资料

档案表单支持农历闰月、未知出生时刻和精确到秒的录入。默认档案及个人、亲友分组随账号同步。由八字、双人关系或本命盘发起补资料时，保存后回原工具和原成员位置。改默认或删除默认档案时由服务端维护默认档案状态。

## 02.1 六爻基础起卦

首页的「占卜问事」和探索里的「六爻问事」进入 `/pages/divination/index?view=liuyao`。从初爻起逐轮记录，核对页和结果页均把上爻放在最上面。三钱模式每轮从 2、3 面独立取值，先在当前账号或未登录设备的草稿中保存钱面与爻值，再播放落钱动画。跳过动画只结束展示。手动模式保存所录爻值，可修改单爻或撤销最近一爻。

核对六爻后生成一次提交标识，冻结六爻、三钱明细、起卦时间和问题。刷新或丢失响应后沿用同一份提交。旧草稿如仅有爻值，按手动模式续做。历史结果继续显示原有卦象，带钱面的新结果逐轮回看钱面并支持点爻看释义。

墨紫漆案素材使用内置 ImageGen，提示词为写实暗紫漆桌、三枚方孔铜钱、克制的卦线刻痕和暖金侧光，铜钱位于靠右上方，左侧与下方为界面留空，竖向裁切仍保留三枚钱，画面没有文字或界面元素。Web 横版为 `static/h5/liuyao/desk.webp`（1536×1024，66,450 B），竖版为 `static/h5/liuyao/desk-mobile.webp`（640×960，36,566 B）。微信竖版为占卜分包的 `pages/divination/static/liuyao-desk.jpg`（480×720，29,253 B）。场景失败时使用紫底和面板，点击区仍可操作。

## 02.4 星座骰子、答案之书与专题

星骰使用 `dice-2` 映射，依次抽行星位、星座和宫位。行星位的前十面保留旧索引，第十一、十二面是北交点和南交点。六边以外形中的符号、名称及颜色区分三枚骰，详情按动力、表达方式与生活场景解释当次骰面。后端随记录保存三个面的映射版本与文案。答案之书 `book-3` 保存条目 ID、内容版本与原句，连续翻页排除上一条，旧客户端也可按原句排除。两种体验的动画均在收到固定结果后开始。

专题由同一份内容目录提供，首页、探索和收藏使用相同的专题链接。示例页标注样例，开始体验使用目录中的真实工具路由，三张牌专题指定 `timeline` 牌阵。专题失效时返回探索。桌面与 H5 已验证重掷后回看、翻页丢失响应后的同请求重试、减少动效、收藏和专题路由。微信构建已通过。

## 03.3 星象月历、万年历与节气

从今日进入 `view=calendar`，可查看 1901–2099 年的公农历、闰月和当日星象。选中日期可打开同一天的万年历与老黄历，节气事件可打开对应该节气的图鉴。上次日期和时区保存在设备上。日期格用「天」「事」「休」「班」区分天象、私人事件、休息日和补班日。

日接口在所选时区的 12:00 计算月相状态和照亮比例。月接口按 UTC 缓存求得的朔、望和上下弦，再按选择的时区编入日期。节气使用 `lunar-python` 的 UTC+08:00 节点表换算。事件 ID 含 UTC 时刻，`/pages/today/index?view=star&event=<事件ID>&timezone=<IANA时区>` 可直接打开该事件。对照样本包括 2026-02-02 香港时间的满月及同月接近午夜的雨水。 [香港天文台 2026 年年历](https://www.hko.gov.hk/en/gts/astron2026/almanac2026_index.htm)

中国大陆班休录入 2025–2027 年通知。其他年份保留历法节日，班休栏显示资料未收录。 [2025 年通知](https://www.forestry.gov.cn/c/www/szxx/594663.jhtml) · [2026 年通知](https://www.beijing.gov.cn/zhengce/zhengcefagui/202511/t20251104_4258873.html) · [2027 年通知](https://big5.www.gov.cn/gate/big5/www.gov.cn/zhengce/content/202611/content_7085101.htm)

## 04.1 探索目录与问题入口

探索目录共用工具名、别名、关键词、栏目和资料要求。六类问题从同一份配置读取主入口及替代工具。桌面和 H5 使用相同的搜索排序，示例在入口标注。返回目录会恢复关键词、分类和滚动位置，包括从万年历、专题及独立问题页返回。

## 05.4 组合盘与进阶星盘

从探索的「专业星盘」、本命盘和比较盘进入进阶星盘。工具包含组合盘、日返、月返、三限 I、次限、真太阳弧、法达、年小限和地点重置。进阶盘按本次所选档案、坐标及时区生成，回看从账户记录打开固定快照。时空盘与马盘 A/B 显示暂不开放。算法、搜索区间、古典周期表、手算样本及独立星历对照见 [进阶星盘计算口径](../docs/advanced-astrology.md)。

## 06.1 专业角色、证据与模型联调

AI 角色卡从角色接口读取用法、支持的体验种类及模型配置状态。塔罗师读取牌阵与日签，占卜师读取六爻、问签、星骰和答案之书，占星师读取本命盘、比较盘与行运，报告助手按已生成的八字或星盘资料核对结论。可从角色开始空白对话，也可从原始结果带着资料开启。追问提示只填入输入框，发送或主动重试后才发起模型请求。

由后端核对会话归属、角色资料范围及当前关联。查阅同一份体验的具体牌位、爻位、星体、相位和参数后，才能引用对应依据。点击引用可读原字段、来源和计算版本，并可打开有权限的原记录。切换关联资料后，新轮次只带与当前资料相符的历史；旧回复保留当轮引用。模型未配置、超时或输出的引用未通过校验时，体验快照仍可直接打开。

知识检索先按角色及资料主题限制候选，再按别名或同版本向量排序。首批知识的原文、版本、别名与角色在服务端登记，未建向量索引时也能按审核过的条目回答。部署继续使用 Pydantic AI。模型单轮最多 5 次请求、6 次工具调用、合计 10,500 token，每次生成上限 1,000 token。并发与超时读取服务配置。 [Pydantic AI 测试文档](https://pydantic.dev/docs/ai/guides/testing/)

2026-11-30 使用开发机本地 MySQL 的独立测试库，以配置中的 DeepSeek `deepseek-flash` 发出一轮合成塔罗问题。返回牌位「此刻」、星币五正位，以及指向第一张牌和审核知识条目的引用。该轮记录 4 次模型请求、7,929 输入 token 与 1,822 输出 token。另一套测试模型环境的单个 Uvicorn 进程空闲 RSS 约 138 MiB。桌面和 H5 已验证缺资料追问、引用弹层、生成超时与主动停止。

## 06.2 会话历史与断线恢复

历史页可按标题或角色搜索，同一份资料可开多条独立会话。归档可恢复，归档期间可回看资料与引用。桌面设置栏和消息区可分别滚动，移动设置栏默认收起，输入区根据可视视口或微信键盘高度调整。回读时可手动回到最新消息。

客户端先保存消息 ID，再请求生成。连接中断后，通过原消息 ID 查询服务端状态，用户可主动重试确认未提交、失败或已停止的消息。已提交的生成在同一服务进程中继续，主动停止以服务端尝试编号定位当前生成。服务进程重启时，未结算的轮次在租约到期后可重试。历史引用保留当轮依据，打开原始记录时重新检查权限。

已用独立 MySQL 和测试模型验证 30 轮回读与 105 轮分页、连接中断后恢复、主动停止和重试、登录后续聊、归档和恢复，以及原始记录删除后的访问控制。累计微信预览主包为 2,023,443 B。账号安全页使用原路由进入分包，微信首页和登录背景沿用原裁切并压缩为 WebP。微信真机的断线和软键盘验收待补。

## 07.2 手相、面相文化图鉴与本机画面检查

从「探索 → 自我探索」进入两张图鉴。旧链接 `view=palm` 和 `view=face` 继续可用。点选图上的标记或位置名称可查看术语、可见位置、文化说明和原始出处。构图示例与本次照片的检查结果分别展示。手纹词条可对照美国国会图书馆的馆藏手纹版画和文献，面部词条可对照《神相全编》馆藏与古籍全文。 [Chiromantia 馆藏](https://www.loc.gov/resource/gdcwdl.wdl_18196/?sp=2&st=gallery) · [《手与掌纹》](https://www.loc.gov/item/02017047/) · [《神相全编》馆藏](https://www.digital.archives.go.jp/file/en/1076359) · [《神相全编·相法》](https://www.shidianguji.com/zh/book/HY1392/chapter/1mb90wfkzavc4)

用户主动拍摄或选图后，接受 15 MB 和 2400 万像素以内的 JPEG、PNG 或 WebP。H5 在浏览器读取文件头、解码及按 EXIF 显示，微信使用系统媒体选择器和 2D 画布。画面检查只取最长边不超过 256 px 的样本，观察整体亮度、亮暗区域、局部细节对比和靠近边框的细节。构图线供用户自己核对是否完整入镜。照片在内存或系统临时文件中使用，允许旋转预览、删除、替换。退出页面释放引用，H5 离开前台时停止摄像头。 [uni-app 图片接口](https://uniapp.dcloud.net.cn/api/media/image.html) · [微信小程序隐私授权说明](https://uniapp.dcloud.net.cn/tutorial/mp-weixin-user-privacy.html)

示意素材使用内置 ImageGen，两个文件各为 688×688 WebP，放在 `apps/client/src/pages/divination/static/culture`。以下为生成提示词。

- `palm.webp`（13,034 B）: Use case: scientific-educational. Create a square, refined editorial illustration for a cultural atlas. One anatomically correct open adult right palm seen directly from the front, upright, with exactly five relaxed slightly separated fingertips, thumb on the viewer's left, wrist partly shown. Natural visible shallow palm creases including the upper transverse crease, middle crease, and arc beside the thumb, illustrated subtly for location. The palm occupies the central 68 percent of the canvas with generous evenly spaced margins. Soft matte peach-beige skin, softly modeled with restrained warm highlights, simple deep plum near-black background (#1b1226), elegant neutral educational plate. Human anatomy and clear placement matter. No text, no symbols, no labels, no guide dots, no objects, no manicure, no dramatic effects, no border.
- `face.webp`（17,950 B）: Use case: scientific-educational. Square editorial illustration for the same dark plum cultural atlas. Fictional adult person with a neutral expression, symmetrical front-on framing from complete hairline to chin and hints of the neck, head centered, eyes open naturally and looking straight ahead. Hair kept off forehead, both brows visible, clear bridge of the nose and lips. Soft matte warm peach-tan skin with restrained soft studio light and simple deep plum near-black background (#1b1226), quietly elegant like a contemporary illustrated museum guide. Face occupies about 70 percent of square height, good even margins. Neutral educational reference, no interpretation or mood inference. No text, no symbols, no dots, no diagram guides, no lettering, no jewelry, no border.

桌面与 H5 使用合成照片验证取消和拒绝、无摄像头、空文件、误选文件、文件体积与分辨率上限、EXIF 方向、手动旋转和删除。相机拍摄和关闭使用浏览器模拟设备验证。微信真机权限与拍摄仍待实测。

## 08.2 合盘邀请、授权与撤销

关系与社区的「合盘邀请」可按账号名发起邀请，公开主页也提供邀请入口。接收方可从消息中心打开邀请，自行选择账号中的出生档案，确认关系摘要或邀请方允许的明细。待确认的邀请 7 天到期。发起方变更档案后，接收方需要按新版邀请确认。

结果使用既有八字四柱关系规则，采用出生地民用时和零点日界，按档案时间精度计算。双方默认只共享关系摘要。匿名链接需双方明确开启，仅显示关系类型和匹配次数。接受后保存当时授权范围内的结果，后续编辑或删除出生档案不会改写这份结果。

任一方撤销都将删除计算快照、匿名摘要和链接，并关闭消息、邀请历史和旧地址中的结果访问。双方仍可查看邀请状态，服务端保留邀请用途、状态、授权范围和授权时间供记录追溯。普通档案和个人解读记录继续由各自账号管理。

## 三端复核

构建后分别在桌面、移动宽度 H5 和微信开发者工具核对首页和各分包入口、结果摘要、详情依据、返回与旧记录回读。部署前在 iOS 和 Android 真机核对已登记的 HTTPS 接口与素材域名、微信授权、牌图展示、系统软键盘、相册权限、分享回流和前后台恢复。
