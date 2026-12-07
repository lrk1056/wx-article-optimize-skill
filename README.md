# 微信公众号文章精编

> 技能标识：`wechat-article-refiner` · WorkBuddy 技能 · 版本 1.0.0 · 作者：刘仁奎

微信公众号文章抓取与精编技能。输入 `mp.weixin.qq.com` 文章链接，完成正文提取、图片/视频解析、去冗余和精编排版，输出一份干净、可读、图文位置正确的 Markdown 文档。

项目按 [WorkBuddy 技能规范](https://open.workbuddy.cn/docs/skill) 组织：`SKILL.md` 携带完整的 YAML frontmatter 元数据，`scripts/wechat_article.py` 承担抓取、解析、渲染与校验；不依赖额外的 Python 包，适合把公众号长文整理为笔记、资料库或二次创作素材。

## 效果展示

![微信公众号文章精编前后版式示意](docs/preview.png)

> 上图为精编前后的版式示意，示例文章与数据为虚构。左图为抓取到的原始 HTML 结构，右图为重排后的 Markdown；实际输出会保留原文图片与视频位置。

## 功能特性

- **脚本化流水线**：`scripts/wechat_article.py` 提供 `fetch` / `extract` / `render` / `validate` / `cleanup` 五个子命令，纯标准库，结果可复现。
- **绕过验证页抓取**：内置包含 `MicroMessenger` 的 User-Agent，用 `urllib` 抓取，不依赖 `curl`。
- **元数据提取**：标题、公众号名称、发布时间，多套正则回退，尽量兼容不同页面结构。
- **正文解析**：按 `div` 嵌套深度截取 `#js_content`，按文档顺序为图片、视频编号。
- **图片完整保留**：优先取 `data-src`，兼容 `src`，还原 `&amp;` 实体。
- **超链接保留**：正文 `<a href>` 转为 `[文字](URL)`，成稿缺失链接会被校验拦截。
- **广告图剔除**：识别文末“关注/扫码”区块、公众号名片和窄幅长图，默认剔除广告图，`--keep-ads` 可保留。
- **临时目录可读**：`extract` 用文章标题重命名时间戳目录，与最终 Markdown 同名。
- **视频分类处理**：腾讯视频、B 站 iframe 可跳转播放；微信原生视频与视频号降级为“封面图 + 播放按钮 + 提示”。
- **结构化重排**：H2/H3 章节、列表、表格、引用块、代码块，禁止空标题。
- **有约束的精简**：目标精简约 30–35%，只删口语过渡、重复引导与广告，不删事实、数据、观点、正文图片和视频。
- **中间产物隔离**：按时间戳创建任务目录，避免并发冲突；解析后按文章标题重命名。校验通过后整个任务目录移入系统回收站，避免残留大文件。
- **交付前校验**：`validate` 检查 H1、归因、空章节、媒体占位符与 `&amp;`，退出码 0 才交付；PASS 后自动清理中间产物。
- **无需 API Key**：全流程只访问公众号文章页面与图片 CDN。

## 目录结构

```text
wechat-article-refiner/
├── SKILL.md           # 技能定义：frontmatter 元数据 + 5 步工作流、排版规范、精简原则
├── scripts/
│   └── wechat_article.py  # fetch / extract / render / validate / cleanup（仅标准库）
├── README.md          # 仓库说明（本文件）
├── LICENSE            # MIT 许可证
└── docs/
    └── preview.png    # 精编前后版式示意
```

技能运行依赖 `SKILL.md` 与 `scripts/wechat_article.py`；`README.md`、`LICENSE` 与 `docs/` 是仓库配套文件，便于阅读与分发。若提交到 WorkBuddy 技能市场，将整个目录打包为 zip 即可。

## WorkBuddy 技能元数据

`SKILL.md` 的 YAML frontmatter 已按规范填写全部必填字段：

| 字段 | 值 |
|:---|:---|
| `name` | `wechat-article-refiner` |
| `display_name` | 微信公众号文章精编 |
| `display_name_en` | WeChat Article Refiner |
| `description` | 用途 + 触发词（微信文章、公众号文章、mp.weixin、精编、优化、重排版等） |
| `description_zh` | 抓取正文、图片与视频，去除冗余并精编为结构化 Markdown |
| `description_en` | Fetch and restructure WeChat articles into clean Markdown |
| `examples_zh` / `examples_en` | 各 3 条“试试这样用”示例 |
| `version` | `1.0.0` |
| `author` | 刘仁奎 |
| `license` | MIT |

发布前检查：`SKILL.md` 位于包根目录、frontmatter 为合法 YAML、必填字段非空。

## 环境要求

| 项目 | 要求 |
|:---|:---|
| 智能体 | WorkBuddy（或支持加载 `SKILL.md`、可执行命令并读写文件的智能体） |
| Python | 3.9+（运行 `scripts/wechat_article.py`，仅标准库） |
| 网络 | 可访问 `mp.weixin.qq.com` 与 `mmbiz.qpic.cn` |
| 回收站 | macOS/Linux 使用系统回收站；Windows 建议安装 `send2trash` |
| API Key | 不需要 |

## 安装

本项目没有需要 `pip install` 的依赖，安装即把技能目录放到智能体可发现的位置。

### WorkBuddy

```bash
# 进入项目目录
cd wechat-article-refiner

# WorkBuddy 用户级技能目录
mkdir -p ~/.workbuddy/skills
ln -s "$(pwd)" ~/.workbuddy/skills/wechat-article-refiner
```

安装后重启 WorkBuddy，在【专家·技能·连接器】→【技能】中即可看到并调用。

### 提交到技能市场

```bash
cd ..
zip -r wechat-article-refiner.zip wechat-article-refiner \
  -x "*/.git/*" "*/.DS_Store" "*/output/*" "*/__pycache__/*" "*.pyc"
```

在 WorkBuddy 市场【添加技能】中上传 zip。解析失败时优先检查 `SKILL.md` 是否在包根目录、frontmatter 是否合法。

### 其他智能体

```bash
# Claude Code 用户级技能目录
mkdir -p ~/.claude/skills
ln -s "$(pwd)" ~/.claude/skills/wechat-article-refiner
```

或将 [`SKILL.md`](SKILL.md) 加入 Rules / 自定义指令，或作为系统提示加载。不同产品的技能目录规范不同，请以其文档为准。

## 配置

| 配置项 | 是否必需 | 说明 |
|:---|:---:|:---|
| 文章 URL | 是 | 形如 `https://mp.weixin.qq.com/s/...` |
| Python | 是 | 3.9+，运行 `scripts/wechat_article.py` |
| 输出目录 | 可选 | 默认 `output/wechat-article-refiner/` |
| 中间产物 | 可选 | 默认在 `validate` PASS 后移入系统回收站；`--keep-intermediates` 可保留 |
| User-Agent | 内置 | 必须包含 `MicroMessenger`，否则会进入验证页 |
| API Key | 不需要 | 不调用任何付费接口 |

> 若文章需要登录或已被删除，抓取会失败；技能会提示“抓取可能失败”，并建议在浏览器中打开后手动复制正文，而不是强行解析验证页。

## 使用方法

### 1. 精编并重排

```text
请精编这篇公众号文章，整理成 Markdown：
https://mp.weixin.qq.com/s/xxxxx
```

### 2. 只提取正文

```text
把这篇公众号文章的正文提取出来，保留图片位置：
https://mp.weixin.qq.com/s/xxxxx
```

### 3. 指定输出文件名

```text
重排这篇文章，保存为 output/wechat-article-refiner/AI编程上下文管理.md：
https://mp.weixin.qq.com/s/xxxxx
```

### 4. 处理含视频的文章

```text
整理这篇公众号文章，视频要保留在原位置：
https://mp.weixin.qq.com/s/xxxxx
```

技能会根据视频类型生成不同的卡片：腾讯视频/B 站可点击跳转；微信原生视频与视频号显示封面和“请在微信中查看”提示。

## 输出说明

```text
output/wechat-article-refiner/
├── {文章标题}.md                  # 最终 Markdown
└── tmp/                           # 校验通过后整体移入系统回收站
    └── {文章标题}/
        ├── wechat_article.html    # 原始 HTML
        ├── article_content.html   # 正文 HTML
        ├── assets.json            # 元数据、图片/视频、链接、广告图清单
        ├── draft.md               # 写作草稿（含占位符）
        ├── article_images.txt     # 图片 URL 列表
        ├── article_videos.txt     # 视频信息列表
        └── article_text.txt       # 纯文本
```

最终文件以 `# 文章标题` 开头，紧随其后是归因块：

```markdown
# 文章标题

> 原文：[文章标题](原始URL)  
> 公众号：公众号名称  
> 发布时间：YYYY-MM-DD
```

`validate` 通过后，`tmp/{文章标题}/` 会作为一个整体移入系统回收站；需要保留 `assets.json` 与 txt 复核时，运行 `validate --keep-intermediates`。

## 工作流程

```text
① fetch     用 MicroMessenger UA 抓取 HTML，记录 bytes / content_div
② extract   解析元数据、正文、图片、视频，生成 assets.json 与纯文本
③ write     按原文结构写 draft.md，用 {{IMAGE_n}} / {{VIDEO_n}} 标注媒体位置
④ render    按 assets.json 替换占位符，生成最终 Markdown
⑤ validate  结构校验，PASS 后把任务目录移入回收站并展示
```

完整命令：

```bash
TASK="output/wechat-article-refiner/tmp/$(date +%Y%m%d-%H%M%S)"
python3 scripts/wechat_article.py fetch "<文章URL>" --out "$TASK"
# extract 会把目录重命名为文章标题，并输出 task_dir
TASK=$(python3 scripts/wechat_article.py extract "$TASK" --source-url "<文章URL>" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["task_dir"])')
# 阅读 $TASK/article_text.txt，写作 $TASK/draft.md
python3 scripts/wechat_article.py render "$TASK" "$TASK/draft.md" \
  --out "output/wechat-article-refiner/<文章标题>.md"
python3 scripts/wechat_article.py validate "$TASK" \
  "output/wechat-article-refiner/<文章标题>.md"
```

`validate` 默认在 PASS 后清理任务目录；需要复核时追加 `--keep-intermediates`。`extract` 支持 `--keep-ads`（保留文末广告图）和 `--no-rename`（不改目录名）。

### 为什么用占位符

解析阶段按 DOM 顺序为图片、视频编号，写作阶段只引用 `{{IMAGE_n}}` / `{{VIDEO_n}}`，渲染阶段按 `assets.json` 替换。这样模型不需要手写长 URL，也不会因 iframe 的 `data-src` 被误当作图片而导致图文错位。

### 精简原则

| 删除 | 保留 |
|:---|:---|
| 口语化过渡句 | 所有事实、数据、数字 |
| 重复的引导语与预告 | 核心技术观点与洞察 |
| 末尾推荐广告、引流内容 | 代码、命令、配置示例 |
| 无信息量的形容词堆叠 | 所有图片与视频 |
| — | 上下文过渡与衔接语句 |

## 排版规范

| 内容类型 | Markdown 形式 |
|:---|:---|
| 文章标题 | `# 标题`（全文唯一 H1） |
| 主要章节 | `## 章节名` |
| 子主题 | `### 子主题名` |
| 代码/命令 | 带语言标注的 fenced code block |
| 对比/模式/档位 | 表格 |
| 核心观点/小结 | `>` 引用块 |
| 图片 | `{{IMAGE_n}}`，渲染后为 `![IMAGE_n](url)` |
| 可嵌入视频 | `{{VIDEO_n}}`，渲染后为 `<figure>` + 封面图 + 播放按钮 + 跳转链接 |
| 微信原生/视频号 | `{{VIDEO_n}}`，渲染后为 `<figure>` + 封面图 + 播放按钮 + 微信内查看提示 |

每个 H2/H3 下必须至少有一段正文或一张图片，禁止空标题。占位符每行一个，不要嵌入段落中间。

## 验证清单

`validate` 会自动检查，全部通过才返回 0：

1. 文件非空，且只有 1 个 H1。
2. H1 后 15 行内存在 `> 原文：` 归因行。
3. 每个预期 `IMAGE_n` 都已出现在成稿中。
4. 每个预期 `VIDEO_n` 都有 `data-video` 卡片或 `📹 VIDEO_n` 链接。
5. `assets.json.links` 中的 URL 全部出现在成稿中。
6. 无遗留 `{{IMAGE_n}}` / `{{VIDEO_n}}` 占位符。
7. 无空 H2/H3 章节。
8. URL 中无 `&amp;`。
9. H2 少于 3 个时给出告警（不阻断）。

## 常见问题

**Q：抓取到的是“环境异常”验证页？**

User-Agent 必须包含 `MicroMessenger`。技能已内置规定 UA；若仍失败，说明微信对当前网络/IP 有限制，建议在浏览器打开后手动复制正文。

**Q：图片在 Markdown 中无法显示？**

公众号图片 URL 带防盗链，部分渲染器需要 Referer 或允许外链。技能会保留原始 `mmbiz.qpic.cn` 链接并还原 `&amp;`；如需离线保存，可自行下载图片并替换为相对路径。

**Q：视频为什么不能直接播放？**

微信原生视频（`wxv_` 前缀）和视频号只能在微信环境播放，无法通过公共 URL 在浏览器中嵌入。技能会生成封面卡片与提示，这是有意的降级方案。

**Q：会删掉原文图片吗？**

正文图片都会保留；文末广告/关注卡片图默认识别并剔除，如需保留可加 `--keep-ads` 重跑 `extract`。

**Q：中间产物去哪了？**

`validate` 通过后，任务目录会整体移入系统回收站，不会永久删除。需要复核时加 `--keep-intermediates`；也可以手动运行 `cleanup <任务目录>`。

**Q：支持批量处理多篇文章吗？**

`SKILL.md` 以单篇流程为主。批量场景可对每篇文章分别发起一次任务，或在上层自行循环。

## 安全与合规

- 仅处理用户有权访问的公开文章，遵守微信平台规则与著作权规定。
- 不抓取登录后内容、付费内容或私人文章。
- 不绕过访问控制；遇到验证页时如实告知用户。
- 输出保留原文链接与公众号归因，便于溯源。
- 不收集、不上传用户数据；无内置密钥。

## 许可证

[MIT License](LICENSE)