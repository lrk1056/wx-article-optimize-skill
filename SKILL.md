---
name: wechat-article-refiner
display_name: 微信公众号文章精编
display_name_en: WeChat Article Refiner
description: "抓取微信公众号文章（mp.weixin.qq.com）并重排为结构化 Markdown：提取正文、图片与视频，删除口语过渡、重复引导和广告。当用户给出公众号文章链接，要求精编、优化、重排版、重新排版、提炼、结构化或整理成 Markdown 时使用。触发词：微信文章、公众号文章、微信链接、mp.weixin、精编、优化、重排版、restructure。"
description_zh: "抓取公众号文章正文、图片与视频，去除冗余并精编为图文位置正确的结构化 Markdown。"
description_en: "Fetch WeChat official-account articles and restructure them into clean, well-organized Markdown while keeping every image and video in place."
examples_zh:
  - "优化这篇公众号文章，整理成 Markdown：https://mp.weixin.qq.com/s/xxxxx"
  - "把这篇公众号文章的正文提取出来，保留图片和视频位置：https://mp.weixin.qq.com/s/xxxxx"
  - "重排这篇文章并保存为 output/wechat-article-refiner/AI编程上下文管理.md：https://mp.weixin.qq.com/s/xxxxx"
examples_en:
  - "Optimize this WeChat article and convert it to Markdown: https://mp.weixin.qq.com/s/xxxxx"
  - "Extract the body text of this WeChat article, keeping images and videos in place: https://mp.weixin.qq.com/s/xxxxx"
  - "Restructure this article and save it as output/wechat-article-refiner/context-management.md: https://mp.weixin.qq.com/s/xxxxx"
version: 1.0.0
author: 刘仁奎
license: MIT
---

# 微信公众号文章精编

把公众号文章整理为干净、可读、图文位置正确的 Markdown。抓取、解析、媒体渲染与结构校验由 `scripts/wechat_article.py` 完成（Python 3.9+ 标准库），模型只负责理解内容与重写正文。正文超链接转为 Markdown 链接保留；文末广告/关注卡片图默认识别并剔除。

## 适用场景

- 用户给出 `https://mp.weixin.qq.com/s/...` 链接，要求优化、重排版、提炼、结构化或转为 Markdown。
- 需要保留原文图片与视频位置，删除口语过渡、重复引导与广告的长文整理。
- 需要输出带原文归因、可直接归档或二次编辑的 Markdown。

不适用：非公众号链接、需要登录或付费的私有文章、批量抓取站群、绕过访问控制。

## 输入参数

| 参数 | 必填 | 说明 |
|:---|:---:|:---|
| 文章 URL | 是 | `https://mp.weixin.qq.com/s/...` |
| 输出文件名 | 否 | 默认由文章标题清洗生成 |
| 输出目录 | 否 | 默认 `output/wechat-article-refiner/` |
| 中间产物 | 否 | `validate` PASS 后默认移入系统回收站；加 `--keep-intermediates` 保留 |
| 精简强度 | 否 | 默认约 30–35%，只删冗余，不删事实 |
| 视频处理 | 否 | 默认保留；脚本按来源生成可跳转卡片或微信内查看提示 |
| 广告图处理 | 否 | 默认识别并剔除文末广告/关注卡片；`--keep-ads` 可保留 |

## 前置条件

- 可访问 `mp.weixin.qq.com` 与 `mmbiz.qpic.cn`；文章公开可访问，无需 API Key。
- Python 3.9+，仅标准库，无需安装依赖。
- 可读写工作区文件；需要把最终文件展示给用户。
- 可使用系统回收站；Windows 无 `send2trash` 时会提示保留任务目录。

## 执行约束

- 抓取必须使用脚本内置的 `MicroMessenger` User-Agent；不得绕过登录、付费或权限控制。
- 必须保留所有正文图片与视频；文末广告/关注卡片图默认剔除，`--keep-ads` 时全部保留。
- 必须保留正文中的超链接，提取阶段转为 `[文字](URL)`，写作时不得丢弃。
- 精简比例约 30–35%，不得删除核心论点或制造空章节。
- 必须保留原文链接、公众号名称、发布时间归因。
- 媒体一律通过 `{{IMAGE_n}}` / `{{VIDEO_n}}` 占位符引用，不得手写、改写或补造媒体 URL。
- 不抓取、不保存、不上传账号凭据或个人隐私。

## 验收标准

- `validate` 命令退出码为 0（PASS）。
- 唯一 H1，H1 后 15 行内存在 `> 原文：` 归因块。
- 图片与视频占位符全部替换，数量与 `assets.json` 一致。
- `assets.json` 中的链接 URL 全部出现在成稿中。
- H2 章节建议不少于 3 个；不存在空标题。
- URL 中无 `&amp;`。
- `validate` PASS 后任务目录默认移入系统回收站；加 `--keep-intermediates` 时保留 `assets.json` 与 txt 供复核。

## 工作流

```text
fetch → extract → 写草稿（占位符）→ render → validate → 交付
```

| 命令 | 作用 |
|:---|:---|
| `fetch` | 用 MicroMessenger UA 抓取 HTML，写入 `fetch.json` |
| `extract` | 提取标题/公众号/时间、正文、图片、视频、超链接，剔除广告图，生成 `assets.json`，并把任务目录重命名为文章标题 |
| `render` | 把草稿中的 `{{IMAGE_n}}` / `{{VIDEO_n}}` 渲染为图片与视频卡片 |
| `validate` | 校验 H1、归因、空章节、媒体数量、超链接、占位符与 `&amp;`；PASS 后默认把任务目录移入回收站 |
| `cleanup` | 手动把任务目录移入系统回收站 |

以下命令在技能目录执行；若当前目录不同，把 `scripts/wechat_article.py` 换成该技能目录下的绝对路径。

## Step 1: 抓取

```bash
TASK="output/wechat-article-refiner/tmp/$(date +%Y%m%d-%H%M%S)"
python3 scripts/wechat_article.py fetch "<文章URL>" --out "$TASK"
```

- 成功时输出 `bytes`、`content_div`、`path`，`content_div` 应为 `true`。
- 退出码 3 或提示 `#js_content` 缺失：大概率抓到了验证页。告知用户文章需公开可访问，或建议在浏览器打开后复制正文；不要解析验证页。
- 页面小于 10KB 时脚本会告警，结合正文是否为空判断是否可用。
- `$TASK` 是时间戳目录，天然隔离并发任务。记录实际路径；若执行环境每条命令都新建 shell，后续直接使用该路径，不要依赖变量。

## Step 2: 解析

```bash
python3 scripts/wechat_article.py extract "$TASK" --source-url "<文章URL>"
```

- `extract` 会把时间戳目录重命名为文章标题（如 `tmp/<文章标题>/`），并输出新的 `task_dir`。**后续步骤使用输出里的 `task_dir`**，不要继续用旧的 `$TASK`。
- 不想重命名时加 `--no-rename`；想保留广告图时加 `--keep-ads`。

产出均在新任务目录：

| 文件 | 内容 |
|:---|:---|
| `assets.json` | 结构化清单：标题、公众号、时间、图片/视频 key 与 URL、`ads`（被剔除的广告图）、`links`（正文链接） |
| `article_text.txt` | 正文纯文本，媒体位置为 `{{IMAGE_n}}` / `{{VIDEO_n}}` |
| `article_images.txt` | `IMAGE_n: URL` |
| `article_videos.txt` | 多行 `key=value` 视频清单 |
| `article_content.html` | 正文 HTML（交付前删除） |

脚本按文档顺序为图片、视频分别编号；视频来源标记为 `wechat`、`tencent`、`bilibili`、`channels` 或 `unknown`。

- 文末出现“点击下方卡片/扫码关注/关注公众号”等标记，或末尾图片是窄幅长图（二维码/关注卡片）时，脚本会把对应图片记入 `ads` 并从正文与占位符中移除。
- 正文 `<a href>` 会转为 `[文字](URL)`，随 `article_text.txt` 提供；`javascript:` 等无效链接会被丢弃。
- 若 `text_chars` 为 0，停止并告知用户抓取失败。

## Step 3: 优化写作

先完整读取 `article_text.txt`、`article_images.txt` 与 `article_videos.txt`，理解文章结构后写 `<任务目录>/draft.md`。

- 以 `# 标题` 开头，紧随归因块（行尾两个空格换行）：

```markdown
# 文章标题

> 原文：[文章标题](原始URL)  
> 公众号：公众号名称  
> 发布时间：YYYY-MM-DD
```

- 缺失字段省略对应行；原文 URL 使用用户提供的链接。
- 在原文对应位置原样写入 `{{IMAGE_n}}` / `{{VIDEO_n}}`，每行一个；不得改写编号、URL 或遗漏媒体。
- 保留原文超链接：`[文字](URL)` 原样保留，不要改成纯文本，也不要改 URL。
- 不要补回 `assets.json` 的 `ads` 图片。
- 只重写文字：保留事实、数据、代码、配置与核心观点；删除口语过渡、重复预告、末尾广告和无信息量的修饰。
- 长文精简约 30–35%，短文本可少删。
- 每个 H2/H3 下必须有正文或媒体，禁止空标题；概述性列举保持为段落，不要拆成空章节。

### 排版规范

| 内容类型 | Markdown 格式 |
|---|---|
| 文章标题 | `# 标题`（H1，全文唯一） |
| 主要章节 | `## 章节名`（H2） |
| 子主题 | `### 子主题名`（H3） |
| 代码/命令 | ` ```bash ` 或 ` ```python ` fenced code block |
| 对比/模式/档位 | 表格（`| 列1 | 列2 |`） |
| 核心观点/小结 | `> 引用块` |
| 图片 | `{{IMAGE_n}}`（渲染后为 `![IMAGE_n](url)`） |
| 视频 | `{{VIDEO_n}}`（渲染后为 `<figure>` 卡片） |

### 精简原则

| 删除 | 保留 |
|:---|:---|
| 口语化过渡句（“那么接下来…”） | 所有事实、数据、数字 |
| 重复的引导语与预告 | 核心技术观点与洞察 |
| 末尾推荐广告、引流内容 | 代码、命令、配置示例 |
| 无信息量的形容词堆叠 | 所有正文图片与视频、上下文衔接 |

## Step 4: 渲染

```bash
OUT="output/wechat-article-refiner/<文章标题>.md"
python3 scripts/wechat_article.py render "<任务目录>" "<任务目录>/draft.md" --out "$OUT"
```

- 图片渲染为 `![IMAGE_n](url)`；视频渲染为 `<figure>` 卡片（封面 + 播放按钮）。
- 腾讯视频、B 站生成可点击跳转链接；微信原生视频（`wxv_`）与视频号生成“请在微信中查看”提示。
- 若提示仍有未替换占位符，补齐草稿后重跑 `render`，不要手工替换。
- 文件名由标题清洗：去除特殊字符，空格替换为下划线。

## Step 5: 校验与交付

```bash
python3 scripts/wechat_article.py validate "<任务目录>" "$OUT"
```

- 退出码 0 才能交付；非 0 时按报错修复草稿，重跑 `render` 与 `validate`。
- 默认在 PASS 后把整个任务目录移入系统回收站；需要复核时加 `--keep-intermediates`。
- 回收站不可用时会给出 WARN 并保留目录，不会永久删除；也可手动运行 `cleanup`。
- 用 `present_files` 展示最终 Markdown。
- 任务目录已按标题命名，与最终 Markdown 同名，便于在回收站中识别。

## Pitfalls

- **验证页**：缺少 `MicroMessenger` UA 时微信返回“环境异常”。`fetch` 已内置 UA；仍失败说明当前网络/IP 受限，不要强行解析验证页。
- **`#js_content` 缺失**：通常是链接失效、文章被删或需要登录。如实告知用户，建议浏览器打开后复制正文。
- **占位符错位**：`{{IMAGE_n}}` / `{{VIDEO_n}}` 必须来自 `article_text.txt`，编号与 `assets.json` 一致；`render` 按 key 替换，改号会导致图文错位。
- **`&amp;`**：脚本已在提取时还原；不要从原始 HTML 手工复制 URL，否则会出现未还原实体。
- **超大文章**：先读完 `article_text.txt` 再重构，不要凭前几段猜测结构或删减后半部分。
- **视频降级**：`wxv_` 与视频号无法在微信外播放，这是有意的降级方案；不要改写成失效的 iframe。
- **超链接丢失**：正文链接在 `article_text.txt` 中已是 `[文字](URL)`，写作时整段复制；`validate` 会对比 `assets.json.links`，缺链接直接报错。
- **广告图误判/漏判**：脚本依据文末“点击下方卡片/扫码关注”等标记、`<mp-common-profile>` 名片和窄幅长图比例识别；若正常结尾图被误删，用 `--keep-ads` 重跑 `extract`；若广告图未被识别，检查 `assets.json.ads` 并把情况反馈给维护者。
- **目录重命名**：`extract` 只重命名时间戳目录；若传入自定义目录名则保持不变。重命名后必须使用输出的 `task_dir`。
- **渲染器限制**：若 Markdown 渲染器剥离内联 CSS，视频封面仍可见，播放按钮叠加效果会丢失；不要为此改写为纯链接。

## 校验项

`validate` 实际检查以下内容，全部通过才输出 PASS：

1. 文件非空，且只有 1 个 H1。
2. H1 后 15 行内存在 `> 原文：` 归因行。
3. 每个预期 `IMAGE_n` 都已出现在成稿中。
4. 每个预期 `VIDEO_n` 都有 `data-video` 卡片或 `📹 VIDEO_n` 链接。
5. `assets.json.links` 中的 URL 全部出现在成稿中。
6. 无遗留 `{{IMAGE_n}}` / `{{VIDEO_n}}` 占位符。
7. 无空 H2/H3 章节。
8. URL 中无 `&amp;`。
9. H2 少于 3 个时给出告警（不阻断）。
