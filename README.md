# pjsk查询工具

<img src="logo.png" width="128" height="128" alt="pjsk查询工具图标">

适用于 AstrBot 4.29.1–4.x 的世界计划日服卡面与活动图鉴插件，支持两服当前活动、榜线、时速及结算预测。插件标识为 `astrbot_plugin_pjsk`，展示名为 **pjsk查询工具**。作者为 lijunlin66，版本为 1.6.4。

## 数据来源

**使用日服游戏数据的社区镜像，不是 SEGA 官方开放 API，也不是官方合作插件。** 默认 master 和卡图来自 Sekai-World；可配置兼容的 Haruki 日服 master 镜像。 未找到可直接用于此插件的官方公开卡片数据库接口。镜像更新可能滞后、暂时不可用；查询仅显示已到 `releaseAt` 的卡片。管理员可配置兼容相同 JSON 结构的数据源和图片根地址。

- [Haruki 日服 master 镜像](https://sekai-master-cdn.haruki.seiunx.com/haruki-sekai-master/master/cards.json)
- [日服 master 数据仓库](https://github.com/Sekai-World/sekai-master-db-diff)
- [Sekai Viewer](https://github.com/Sekai-World/sekai-viewer)：用于核实图片路径与技能占位符含义；本插件独立实现查询和渲染，没有复制上游代码。
- [游戏官方角色介绍](https://pjsekai.sega.jp/character/index.html)

## 安装

在 AstrBot WebUI 插件管理中选择从链接安装，填写：

```text
https://github.com/lijunlin66/pjsk_search_plugin
```

也可上传 `astrbot_plugin_pjsk-1.6.4.zip`，然后启用。也可将此目录放入 `AstrBot/data/plugins/astrbot_plugin_pjsk` 后重载。依赖由 `requirements.txt` 声明：HTTPX、Pillow、pjsekai-scores-rs。Python 需 3.10 或以上，以所用 AstrBot 版本的 Python 要求为准。

默认无需密钥、游戏账号、浏览器或额外渲染服务。附带 Noto CJK 中日文字体及 OFL 许可证，Linux 容器也可直接绘图。需能访问 `sekai-world.github.io` 与 `storage.sekai.best`。当前声明和验证目标为 OneBot v11（`aiocqhttp`）；其他平台未做实际适配器验证。

源码仓库：[lijunlin66/pjsk_search_plugin](https://github.com/lijunlin66/pjsk_search_plugin)，默认分支 `main`。`metadata.yaml` 已填写实际仓库地址，可通过仓库链接安装；尚未提交 AstrBot 插件市场。插件图标由维护者提供，按官方建议缩放为 256×256 PNG，保留原图内容。

## 目录结构

```text
astrbot_plugin_pjsk/
├── main.py                 # AstrBot Star 类、指令、生命周期
├── metadata.yaml           # 插件识别与版本
├── _conf_schema.json       # WebUI 配置模板
├── requirements.txt        # 运行依赖
├── logo.png                # 插件图标
├── domain/                 # 角色/卡片索引、活动筛选、资料计算
├── services/               # 异步数据源、缓存、歌曲/榜线、发送准备
├── rendering/              # 卡面、活动、歌曲、帮助图绘制
├── assets/
│   ├── images/             # 卡框、属性和稀有度图标
│   ├── fonts/              # 字体及 OFL 许可证
│   └── SOURCES.md          # 素材来源与权利说明
├── docs/MAINTENANCE.md      # 维护、升级及排障说明
├── tests/                  # 离线回归用例
├── README.md
├── CHANGELOG.md
└── LICENSE
```

按职责划分内部目录是本插件的组织方式；[AstrBot 官方规范](https://docs.astrbot.app/dev/star/guides/simple.html)要求的 `main.py` 入口、Star 类及其指令处理器继续保留在根目录。元数据、配置模板、依赖声明和图标也保留原位置。内部使用相对导入，不修改解释器路径；资源路径按模块位置定位，支持从不同工作目录加载。

下载文件、主数据、帮助与成图仍写入 `data/plugin_data/astrbot_plugin_pjsk/`，符合[官方大文件存储规范](https://docs.astrbot.app/dev/star/guides/storage.html)，不随源码目录搬迁，不改已有实例配置。

## 指令

默认唤醒前缀为 `/`，若 AstrBot 修改了前缀，使用相应前缀。

| 指令 | 作用 |
| --- | --- |
| `/查卡` | 帮助 |
| `/card 1395` | 按日服卡片 ID 发送原图，花前、花后依次放在同一条消息中；只有一种形态时发送一张 |
| `/pjsk查询帮助` | 一张图片查看查卡、活动筛选、当前活动与榜线的全部用法 |
| `/查卡 花里实乃里` | 中文全名搜索 |
| `/查卡 实乃里`、`/查卡 mnr` | 名字、缩写搜索 |
| `/查卡 Hanasato Minori` | 英文全名，兼容姓在前或名在前 |
| `/查卡 MMJ`、`/查卡 MORE MORE JUMP!` | 团队搜索，支持带空格全名 |
| `/查卡 1441` | 卡片 ID 精确查询 |
| `/查卡角色` | 列出全部 26 位角色、别名及团队别名 |
| `/查卡更新` | AstrBot 管理员手动刷新主数据 |

主指令为 `/查卡`；兼容 `/pjsk`、`/pjsk查询`、`/pjsk查卡`、`/查卡牌`。`/查卡角色`、`/查卡更新` 也分别兼容 `/pjsk角色`、`/pjsk更新`。还可搜索日文原始卡名片段。纯数字优先作为卡片 ID；25 时团可用 `n25` 或 `25时`，初音未来可用 `miku` 或中文姓名。

团队包括 Leo/need（ln）、MORE MORE JUMP!（mmj）、Vivid BAD SQUAD（vbs）、Wonderlands×Showtime（wxs/ws）、25時、ナイトコードで。（n25）、VIRTUAL SINGER（vs）。团队检索也包含支援该团队的虚拟歌手卡；单查 `vs` 则匹配虚拟歌手本身。

## 活动查询（1.2.0）

| 指令 | 说明 |
| --- | --- |
| `/查活动`、`/查活动 帮助` | 本地缓存的图片指引 |
| `/活动列表`、`/活动图鉴` | 所有已开启活动，极大结果按条目拆为 2–3 张、同一条消息发送 |
| `/查活动 mnr` | 有实乃里活动关联卡的活动，包含报酬卡 |
| `/查活动 205` | 编号详情：标题横幅、时间、类型、属性、加成角色、关联卡片、首发卡池 |
| `/查活动 cute 心羽` | 同时满足属性与角色条件 |
| `/查活动 mmjrin` | 活动卡含 MMJ 支援的镜音铃 |
| `/查活动 mmj len` | MMJ 箱活且活动卡含镜音连 |
| `/查活动 vbs ws` | 加成真人团队恰好为这两团 |
| `/查活动 vbs rui` | 加成含 VBS 和类所属团，且活动卡有类 |
| `/查活动 25h混`、`/查活动 25h加成` | 加成团队包含 25 时，不限定是否还有其他团队 |
| `/查活动 箱活 蓝星`、`/查活动 混活 5v5` | 团队范围、属性与活动类型组合 |

`/查询活动`、`/pjsk活动` 也是查询别名。条件用空格隔开；支持马拉松/普通、5v5/嘉年华、WL；属性支持英文和粉花、紫月、蓝星、橙心、绿草及颜色单字；角色复用查卡别名（包括自定义别名），团队额外支持 `25h`。两个角色须同时有活动关联卡。纯数字表示活动编号，连请用 len，团队 ln 优先表示 Leo/need。

箱活/混活按加成中的真人团队数区分，早期活动缺少明确 unit 时从加成表推导；World Link 可能包含跨团加成或没有固定属性，不强行标注单一属性。角色检索依据 eventCards，加成角色来自 eventDeckBonuses，均不等同于全部剧情登场角色。卡池匹配活动期间开池且 pickup 含本期活动卡的记录，不把后续复刻计为本期首发。暂无关联记录时明确显示缺失。

只展示已经开启的日服活动（包括进行中和已结束），列表时间按 UTC+8，结束取 aggregateAt 结算时间。列表与查询结果完整保留全部条目；预计高度超过 14000 的活动图在绘制前按活动条目均衡拆成 2–3 张，每张标明序号和总数，全部图片在同一条消息内发送，不另发计数消息。小结果仍合成单图。资源缺失时保留文字和占位，缺图结果不进入成图缓存。

查卡和查活动无参数/帮助、无匹配结果均返回统一的完整帮助图，也可直接输入 `/pjsk查询帮助`。帮助图包含筛选规则、组合示例及国服/日服实时查询指令；小标题加粗，指令与说明固定列对齐，长句在列内换行。无匹配结果时只替换顶部提示，全部指引仍在同一张图片中。帮助图在启动时生成并保存到插件数据目录，再次使用只读本地文件。活动成图完整时缓存 6 小时，数据内容变化自动换键；活动表分源持久缓存，复用现有异步下载、并发限制与失败降级。网络故障会给出故障说明，避免误认为条件不匹配。

## 歌曲与谱面查询（国服曲库，1.4.0）

| 指令 | 说明 |
| --- | --- |
| `/song 歌曲名字或ID` | 歌曲封面、国服标题、创作者、上线时间、难度等级与总音符数 |
| `/song 告诉你的世界`、`/song 洛基` | 支持中文译名、俗称及日文原名 |
| `/谱面查询 1` | 返回一张国服 MASTER 谱面图 |
| `/谱面查询 1 mas`、`/谱面查询 1 master` | 难度全称与缩写均可 |
| `/谱面查询 ロキ ex`、`/谱面查询 2 expert` | 指定 EXPERT 难度 |

难度还支持 easy/ez、normal/nm、hard/hd、append/apd，忽略大小写。难度与歌曲名称之间使用空格；不填写难度时默认 master。成功的谱面查询仅返回一张谱面图。

曲库和难度以国服 `musics`、`musicDifficulties` 为准，只显示已到 publishedAt 的曲目。日服数据仅补充同 ID 的日文检索名，不把日服独占或国服尚未上线的曲目加入结果。国服封面与原始 SUS 使用 cn_asset_base，谱面在本地通过 MIT 许可的 [pjsekai-scores-rs](https://github.com/Team-Haruki/pjsekai-scores-rs) 0.6.0 绘制，不复用日服谱面图；支持大画布上限和完整图片上传降级。

别名来源：[MoeSekai-Hub 音乐别名库](https://github.com/StarMoe-org/MoeSekai-Hub)，该库汇集 Haruki 社区维护的中文译名、缩写与俗称。原名和 ID 优先，别名冲突时列出候选；查不到精确匹配时，按名称相似度显示最接近的歌曲，默认 2 首，可在设置面板“歌曲近似候选数量”调整为 1–10。候选明确标记为近似结果，不自动把模糊结果当作谱面目标；再次输入候选 ID 即可查询。社区别名不保证覆盖所有叫法。

歌曲及别名表缓存 6 小时，失败最多复用 7 天旧数据并提示；没有缓存时可降级为 ID/原名搜索。谱面成图缓存 24 小时，完整 URL、国服标题、等级、字体与绘图版本参与缓存键。图片与谱面统一纳入 cache_mb 清理，默认 2048 MB（2 GiB），最大 8192 MB（8 GiB）；不是启动时预分配磁盘空间。已有实例的 cache_mb 保持原值，不因默认值调整自动覆盖。`song_alias_url` 可配置兼容结构的 HTTPS 镜像。

## 当前活动、活动榜线与时速（国服 / 日服）

| 指令 | 说明 |
| --- | --- |
| `/cn当前活动` | 国服正在进行的活动，含卡面缩略图、属性、加成角色、起止时间和剩余时间 |
| `/jp当前活动` | 日服正在进行的活动 |
| `/cn榜线` | 国服当前活动综合榜的常见档位积分和上游更新时间 |
| `/jp榜线` | 日服当前活动综合榜线 |
| `/cn时速` | 国服当前活动综合榜指定档位时速 |
| `/jp时速` | 日服当前活动综合榜指定档位时速 |
| `/cn榜线预测` | 国服当前活动十档当前积分及结算预测，档位与时速相同 |
| `/jp榜线预测` | 日服当前活动十档当前积分及结算预测，档位与国服相同 |

服别由指令中的 cn/jp 前缀确定，不需要另外填写参数。在任一指令后加“帮助”可查看用法。已有查卡及历史活动查询仍为日服。

按所选服的 `startAt ≤ 当前时间 < aggregateAt` 判断正在进行；活动间歇期明确提示没有进行中活动，并在主数据已提供时给出下期开始时间。两服活动 ID 和日期分别读取，不按日服编号推测国服。当前活动图展示社区主数据中的原始标题、本服横幅及本服卡面缩略图；每张卡显示 ID、角色和属性。卡片资料优先复用日服已有目录；需要读取本服 cards 表时逐条精简解析，首次准备可能较慢，之后复用 6 小时的轻量资料缓存与图片缓存。关联资料缺失时明确保留占位说明。

时速固定展示 **T1、T10、T50、T100、T500、T1000、T5000、T10000、T20000、T30000**，不展示全部前 100 名。T100 以内读取上游 `growth_1h`；其余档位结合当前积分与约一小时前的同档位历史采样，按实际 60–70 分钟间隔折算 PT/h，并以 ≈ 标记。未取得有效采样、积分回退或缺少档位时显示“暂无数据”，不补零、不跨活动拼接。开场不足一小时的上游涨分仅覆盖已采集时段。来源为同一公开 API 的 `/churn` 与 `/tier-series`，服别、活动编号、采样时效均校验，缓存 60 秒。

活动榜线来自 Moesekai 公开 v2 API（[接口调用源码](https://github.com/moe-sekai/Moesekai/blob/main/web/src/lib/realtime-ranking-api.ts)、[线路配置](https://github.com/moe-sekai/Moesekai/blob/main/web/src/lib/realtime-ranking-line.ts)）。这是**综合榜活动积分 PT**，不包含 WL 角色单榜和预测分数。只保留档位、积分与时间，不存储玩家昵称、UID 或个人资料。返回的服别、活动 ID、开始与结算时间必须与当前活动一致，避免混服或显示上期榜线。

结算预测按服别和当前活动编号读取 Moesekai 的综合榜预测，缓存 120 秒。预测缺失、采样过期或预测值低于当前积分时，取该档位的本期平均涨分速度外推到结算，并标记 **≈**。外推至少需要开场一小时的有效榜线。缺少有效输入的档位显示“暂无数据”。图中分别标注榜线采样和上游预测时间，最终分数以游戏结算为准。[Moesekai 数据接口调用源码](https://github.com/StarMoe-org/Moesekai/blob/main/web/src/lib/prediction-api.ts)

时间统一显示 UTC+8；“榜线更新时间”是上游采样时刻，“查询时间”是生成结果时刻。榜线按需请求，缓存 60 秒，上游也可能延迟；数据超过 5 分钟会显示延迟提示，超过 15 分钟或时间异常时不再展示积分。允许上游最多 5 分钟的时钟偏差，明显超前时单独标注并保留原始采样时间；国服与日服默认线路失败时尝试已核实的另一条 Moesekai v2 线路。国服改用 `rks-n.exmeaning.com` 共用接口，配置中保存的旧默认域名 `rks-n-cn.exmeaning.com` 自动按新地址请求，无需手动修改；自定义接口仍只请求指定地址。请求失败时只可复用仍在时效内的同一活动缓存并明确标注，不把过期数据当作实时结果。

活动时间表缓存 5 分钟，其他小型关联表缓存 6 小时；按源地址分开持久化，重启可复用。时间表请求失败时可复用不超过 24 小时的缓存并标注；如果无法确认正在进行的活动则报错，不把下一期或刚结束的活动当作当前活动。横幅复用原有图片缓存，缺图保留文字。

日服实时查询在主数据线路找不到进行中活动时检查 Moesekai 活动表。当前活动的加成和卡片资料取自确认本期的线路。若活动表更新失败且无法确认状态，指令会提示稍后重试。

## 展示内容

多卡结果按实装时间和 ID 倒序排列，**全部匹配卡片一次合成一张长图，不分页、不截断**，显示花前花后头像、ID、卡名、稀有度、属性、限定角标与技能类型。图鉴仅取轻量头像并复用本地缓存。输入图中的 ID 可查详情。

单卡显示完整花前、花后卡图，以及所属/支援团队、属性、稀有度、实装时间、供给类型、等级上限、抽卡台词、满级综合力及其口径、综合力成长、技能名、技能 Lv.1–4 与效果条件、特训消耗、专精解锁、关联剧情、剧情加成、专精奖励及对应服装。首发关联卡池、活动与歌曲另外展示横幅、封面及关键资料；衣装缩略图按本卡及所属团队模型匹配。生日/周年卡、不可特训卡、初始已特训且仅有花后的特殊卡会明确标注。

数值口径是**无专精、无剧情加成**；特训后数值包含固定特训加成。剧情加成和奖励另列。技能原文保持日文，效果参数和常见条件以中文显示；随角色等级变化的技能展示区间，通过技能原文显示条件区间。遇到未来新增、尚不支持的公式时明确保留占位符并提示，避免编造数值。

“完整资料”指当前卡片主数据、技能及上述关联培养记录；不提供账号持有信息、实时卡池概率、历史卡池全量归档（仅匹配本卡首发 pickup）或剧情正文。主数据没有的内容不会编造。扩展表失败时显示“无关联记录 / 主数据未提供”，核心卡面查询仍可使用。

## 性能和故障处理

- 复用异步 HTTP 客户端和连接池；不在消息回调中同步请求网络。
- 图鉴下载 `thumbnail/chara` 轻量头像，每个可特训卡取花前花后两个资源；单卡才取 `member` 完整图。卡框、星级、属性图标随插件本地提供。
- 全局图片并发默认 6，上限 8；单卡图片基础时限默认 12 秒，全量图鉴按图片数量扩展等待时限，最多 180 秒，失败或超时只占位，成功图片继续展示。
- 发送前对大图自适应编码，目标不超过 6 MiB；此目标不保证所有 QQ 会话都能直接上传。QQ 仍返回 921/highway 错误时，以 4 MiB、最大边 20000 的完整等比图重试一次，不裁掉卡片、不分页。
- 图片通过官方 `event.send` 发送，成功后才回复卡数；失败时报告发送失败，不返回成功说明。
- 同一 URL 同时请求合并；图片落盘缓存，失败 URL 短时负缓存。成图成功后缓存 5 分钟，不缓存含失败占位图的成图。
- 关联数据按源地址分别持久缓存，精简卡池大表和衣装模型字段；重启可复用，刷新失败保留最近的关联记录。
- 长图逐行绘制，超过常规画布预算或 JPEG 高度限制时使用流式 PNG 编码，避免建立巨大画布。
- 默认图片及成图缓存上限 2048 MB（2 GiB），可配置至 8192 MB（8 GiB），按最近使用时间清理；主数据快照单独保存。
- 主数据首次后台加载；默认每 6 小时检查更新。完整核心表全部成功并通过结构验证后才替换快照；失败保留旧数据并标注。过期缓存可先返回，后台更新。
- 同一实例一次生成一张图，其他查询立即提示稍后重试，避免消息堆积和内存压力。
- 绘图、JSON 解析及大文件操作放入工作线程；插件卸载时取消后台任务并关闭客户端。

持久化文件全部位于 `data/plugin_data/astrbot_plugin_pjsk/`，不会写进插件源码目录。图片和成图缓存可在停用插件后删除以重建；删除主数据快照则下次必须联网准备数据。更换地址和字体后重载插件。

## 配置

在 AstrBot 插件配置页面修改，更换数据地址或字体后重载插件。

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| master_base | Sekai-World GitHub Pages | 日服 master JSON 根地址；兼容镜像可使用 `https://sekai-master-cdn.haruki.seiunx.com/haruki-sekai-master/master` |
| asset_base | `https://storage.sekai.best/sekai-jp-assets` | 日服卡图根地址 |
| image_concurrency | 6 | 下载并发，范围 1–8 |
| image_budget | 12 | 基础时限秒数，范围 3–30；全量图鉴最多扩展至 180 秒 |
| master_ttl_hours | 6 | 主数据检查间隔小时，范围 1–168 |
| cache_mb | 2048 | 图片与成图磁盘缓存 MB，范围 64–8192（最大 8 GiB） |
| song_suggestion_count | 2 | 近似或冲突候选数量，范围 1–10 |
| song_alias_url | MoeSekai-Hub | 兼容音乐别名 JSON 的 HTTPS 地址 |
| font_path | 空 | 自定义中日文字体绝对路径；空值自动选择字体 |
| character_aliases | 空 | 每行 `别名=角色ID`，如 `小实=5` |
| cn_master_base | Haruki 国服镜像 | 国服活动主数据，独立于日服数据 |
| cn_asset_base | Exmeaning 国服镜像 | 国服横幅图片根地址 |
| ranking_jp_base | Moesekai 日服 v2 | 兼容 `/jp/latest` 的公开 API 根地址 |
| ranking_cn_base | Moesekai 国服 v2 | 兼容 `/cn/latest` 的公开 API 根地址 |

### 角色ID与自定义别名

在设置面板的“自定义角色别名”中，每行填写 `别名=角色ID`，例如：

```text
小实=5
小遥=6
葱葱=21
```

保存并重载插件后，可以用 `/查卡 小实` 或 `/查活动 小实` 搜索。角色 ID 用于配置别名，**不是卡片或活动编号**；直接输入 `/查卡 5` 或 `/查活动 5` 会按各自的卡片/活动编号查询。

| 角色ID | 角色 | 团队 |
| --- | --- | --- |
| 1 | 星乃一歌 | Leo/need |
| 2 | 天马咲希 | Leo/need |
| 3 | 望月穗波 | Leo/need |
| 4 | 日野森志步 | Leo/need |
| 5 | 花里实乃里 | MORE MORE JUMP! |
| 6 | 桐谷遥 | MORE MORE JUMP! |
| 7 | 桃井爱莉 | MORE MORE JUMP! |
| 8 | 日野森雫 | MORE MORE JUMP! |
| 9 | 小豆泽心羽 | Vivid BAD SQUAD |
| 10 | 白石杏 | Vivid BAD SQUAD |
| 11 | 东云彰人 | Vivid BAD SQUAD |
| 12 | 青柳冬弥 | Vivid BAD SQUAD |
| 13 | 天马司 | Wonderlands×Showtime |
| 14 | 凤笑梦 | Wonderlands×Showtime |
| 15 | 草薙宁宁 | Wonderlands×Showtime |
| 16 | 神代类 | Wonderlands×Showtime |
| 17 | 宵崎奏 | 25時、ナイトコードで。 |
| 18 | 朝比奈真冬 | 25時、ナイトコードで。 |
| 19 | 东云绘名 | 25時、ナイトコードで。 |
| 20 | 晓山瑞希 | 25時、ナイトコードで。 |
| 21 | 初音未来 | VIRTUAL SINGER |
| 22 | 镜音铃 | VIRTUAL SINGER |
| 23 | 镜音连 | VIRTUAL SINGER |
| 24 | 巡音流歌 | VIRTUAL SINGER |
| 25 | MEIKO | VIRTUAL SINGER |
| 26 | KAITO | VIRTUAL SINGER |

同一个角色可配置多行不同别名；重复别名以最后一行配置为准，自定义别名会覆盖同名角色别名。只接受表中有效的角色 ID；请勿把卡片 ID 填入这里。虚拟歌手的角色 ID 不随支援团队变化；活动中需要指定支援团队时，可使用 `mmjrin` 等团队前缀写法。

设置项采用简短名称，完整范围、默认值与补充规则放在提示中；“图片下载时限”和“自定义角色别名”的说明使用醒目提示显示。其余项目可查看名称旁的说明提示。

## 官方规范对应

依照 [AstrBot 官方插件开发指南](https://docs.astrbot.app/dev/star/plugin-new.html)、[最小实例](https://docs.astrbot.app/dev/star/guides/simple.html)、[消息事件](https://docs.astrbot.app/dev/star/guides/listen-message-event.html)、[插件配置](https://docs.astrbot.app/dev/star/guides/plugin-config.html) 和 [存储规范](https://docs.astrbot.app/dev/star/guides/storage.html) 实现：

- 入口 `main.py`，插件继承 `Star`，构造函数接收 `Context`、`AstrBotConfig`。
- `metadata.yaml` 提供唯一英文插件名、中文展示名、作者、版本和兼容范围；使用当前官方支持的 metadata 自动发现机制，无需旧版 `@register`。
- Handler 全部位于插件类中，前两个参数为 `self`、`event`；命令及管理员权限使用官方 `filter`。
- 日志仅通过 `from astrbot.api import logger`；依赖和后台配置分别放在 `requirements.txt`、`_conf_schema.json`。
- 消息通过 `event.send`、`event.plain_result`、`event.chain_result`、`Image.fromBytes` 输出；实现 `initialize` / `terminate` 生命周期。

## 验证

开发时建议将仓库克隆为插件标识对应的目录名：

```text
git clone https://github.com/lijunlin66/pjsk_search_plugin.git astrbot_plugin_pjsk
cd astrbot_plugin_pjsk
python -m pip install -r requirements.txt ruff
```

然后在插件目录运行：

```text
python -m unittest discover -s tests -v
python -m ruff check .
python -m ruff format --check .
```

自动测试覆盖别名、团队支援卡、数字 ID、未实装过滤、特训状态、技能参数、主数据原子替换、失败保留缓存、图片合并请求、负缓存、并发限制、单图失败、命令正文解析及中文字形渲染。入口测试模拟 AstrBot 边界，不等同于已在真实 QQ 会话发送成功。

已验证环境：AstrBot 4.29.1、Python 3.12.15、HTTPX 0.28.1、Pillow 13.0.0。2026-11-01 快照共 1,472 张卡；实乃里 54 张、MMJ 271 张均完成单张长图生成。实际 QQ 日志已确认 MMJ 上传失败后的降级重试成功。数据会继续增长，网络与平台状态会影响延迟。

维护方法见 [维护指南](docs/MAINTENANCE.md)，版本变更见 [CHANGELOG.md](CHANGELOG.md)。

代码采用 MIT 许可证；附带字体采用 SIL OFL，见 `assets/fonts/OFL.txt`。图标、游戏数据与卡图版权属于 SEGA、Colorful Palette、Crypton 等权利人；代码许可不覆盖游戏素材。随插件的游戏 UI 素材来源见 `assets/SOURCES.md`。

默认别名库原始地址连接失败时自动使用同仓库的 jsDelivr CDN 镜像，两线路分别缓存；自定义 song_alias_url 只使用指定地址。

歌曲资料及近似候选图均展示别名库中已收录的全部别名，保留原始大小写和标点，仅合并完全相同的重复项。别名以标签排列，长词自动换行，画布随内容增高；不会省略长别名或只显示前几条。数量表示当前数据源中已收录的别名数，不代表社区所有叫法均已收集。

别名标签按实际字形边界水平、垂直居中；同一行标签等高，每行作为整体居中，长别名逐行居中。

### 大型活动列表发送（1.4.3）

活动图在绘制前拆分完整活动条目，最多 3 张，各图标记第几张与全量活动数；不把一项活动切成上下两半。所有 Image 组件加入同一条 AstrBot 消息链，只调用一次 event.send，不使用逐张发送或合并转发。每张发送前限制最长边 16000、总像素 1800 万，整条图片消息初始总预算 6 MiB；显式 921/highway 拒绝后，整组一起降到总预算 4 MiB、单图最长边 12000、1200 万像素，仅重试一次。API 超时不能确定是否已送达，因此不自动重试，防止重复消息。

图片大小和接口耗时受 QQ 影响；这些内部控制不是 QQ 官方限制或收图成功保证。实际 QQ 收图由维护者测试。普通查卡仍保留原有全量长图行为。大型活动图按份复用缓存，旧超长图缓存键已失效。

绘制时按目标画布逐条带缩放，单幅绘图最多 1400 万像素；传输层再次核对上限，满足约束的成图直接复用。活动列表跳过仅详情需要的卡池大表，进一步减少内存开销。
