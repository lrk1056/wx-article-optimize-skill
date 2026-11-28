---
name: wx-article-optimize-skill
description: >
  微信公众号文章抓取 + Markdown 优化工作流。当用户给出 mp.weixin.qq.com 文章链接并要求优化、重排版、提炼、结构化处理时触发。
  覆盖 curl + MicroMessenger UA 绕过验证页抓取、HTML 正文提取与图片/视频解析、去冗余保留核心观点的 Markdown 优化、图片与视频链接保留、保存到 output/wx-article-optimize-skill。
  触发词：微信文章、公众号文章、优化、重排版、重新排版、restructure、微信链接、mp.weixin。
---

# 微信文章优化

## 技能定义

### 技能名称

`wx-article-optimize-skill`

### 适用场景

- 用户给出 `https://mp.weixin.qq.com/s/...` 文章链接，要求优化、重排版、提炼、结构化或转为 Markdown。
- 需要保留原文图片与视频位置，删除口语过渡、重复引导与广告的长文整理。
- 需要输出带原文归因、可直接归档或二次编辑的 Markdown。

不适用：非公众号链接、需要登录或付费的私有文章、批量抓取站群、绕过访问控制。

### 输入参数

| 参数 | 必填 | 说明 |
|:---|:---:|:---|
| 文章 URL | 是 | `https://mp.weixin.qq.com/s/...` |
| 输出文件名 | 否 | 默认由文章标题清洗生成 |
| 输出目录 | 否 | 默认 `output/wx-article-optimize-skill/` |
| 精简强度 | 否 | 默认约 30–35%，只删冗余，不删事实 |
| 视频处理 | 否 | 默认保留；可嵌入的跳转，微信原生/视频号降级提示 |

### 前置条件

- 可访问 `mp.weixin.qq.com` 与 `mmbiz.qpic.cn`。
- 具备 `curl` 与文件读写能力；解析片段使用 Python 3.9+ 标准库。
- 文章为公开可访问内容；无需 API Key。

### 执行约束

- 必须使用包含 `MicroMessenger` 的 User-Agent；不得绕过登录、付费或权限控制。
- 必须保留所有图片与视频，保留事实、数据、代码和核心观点。
- 精简比例约 30–35%，不得删除核心论点或制造空章节。
- 视频占位符必须先于图片占位符替换，保证图文/视文顺序。
- 必须保留原文链接、公众号名称、发布时间归因。
- 不抓取、不保存、不上传账号凭据或个人隐私。

### 验收标准

- [ ] 输出文件非空，存在唯一 H1。
- [ ] H1 后存在 `> 原文：` 归因块，至少包含链接、公众号、时间之一。
- [ ] H2 章节不少于 3 个（长文），无空标题。
- [ ] 图片数量不少于原文 `data-src` 图片数（允许布局调整的少量差异）。
- [ ] 视频卡片数量不少于原文视频数。
- [ ] 图片 URL 中的 `&amp;` 已还原为 `&`。
- [ ] 临时 HTML 已清理，保留有内容的 txt 列表。

微信公众号文章抓取 + Markdown 优化标准化工作流。

## Trigger

用户给出 `mp.weixin.qq.com/s/` 或 `mp.weixin.qq.com/s?` 链接，并要求：
- 优化 / 重排版 / 重新排版 / restructure
- 提炼 / 结构化处理
- 整理成 Markdown / 清晰格式

URL pattern：`https://mp.weixin.qq.com/s/**`

---

## Pipeline Overview

```
Fetch (curl+UA) → Extract Metadata → Parse Content (Images + Videos) → Optimize to Markdown → Save & Verify
```

5 步流水线，严格按顺序执行，每步产出作为下步输入。

---

## Step 1: Fetch with MicroMessenger UA

**目标**：绕过微信"环境异常"验证页，获取完整 HTML。

**关键**：User-Agent 必须包含 `MicroMessenger` 字样，否则会被重定向到验证页。

```bash
curl -s -L \
  -H "User-Agent: Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.43(0x18002b2d) NetType/WIFI Language/zh_CN" \
  "<ARTICLE_URL>" \
  -o output/wx-article-optimize-skill/tmp/wechat_article.html && wc -c output/wx-article-optimize-skill/tmp/wechat_article.html
```

**检查**：文件大小应 > 10KB。若 < 5KB，很可能抓到了验证页，需告知用户。

> **中间产物目录**：Step 2 提取标题后，创建 `output/wx-article-optimize-skill/tmp/<文章标题>/` 目录，将 Step 1 的 `wechat_article.html` 移入，后续所有中间文件（`article_content.html`、`article_images.txt`、`article_videos.txt`、`article_text.txt`）均存放于此目录，避免多任务并发冲突。

---

## Step 2: Extract Metadata

**目标**：提取标题、公众号昵称、发布时间，并验证正文 div 存在。

```python
import re
import time

with open('wechat_article.html', 'r', encoding='utf-8') as f:
    html = f.read()

# Extract title (try multiple patterns in order of reliability)
for pat in [r'var msg_title = "(.*?)"', r'og:title.*?content="(.*?)"', r'<title>(.*?)</title>']:
    m = re.search(pat, html, re.DOTALL)
    if m:
        title = re.sub(r'<[^>]+>', '', m.group(1)).strip()
        print(f'Title: {title}')
        break

# Extract author / account name (try multiple patterns)
for pat in [
    r'var nickname\s*=\s*htmlDecode\("(.*?)"\)',
    r'var nickname\s*=\s*"(.*?)"',
    r'<meta\s+name="author"\s+content="(.*?)"',
    r'<meta\s+property="og:article:author"\s+content="(.*?)"',
    r'var author\s*=\s*"(.*?)"',
    r'id="js_author_name_text">(.*?)<',
    r'id="js_name"[^>]*>\s*(.*?)\s*<',
]:
    m = re.search(pat, html, re.DOTALL)
    if m:
        account = re.sub(r'<[^>]+>', '', m.group(1)).strip()
        if account:
            print(f'Account: {account}')
            break

# Extract publish time (try multiple patterns)
publish_time = ''
for pat in [r'var ct\s*=\s*"(\d+)"', r'var publish_time\s*=\s*"(\d+)"', r'"create_time"\s*:\s*"?(\d+)"?']:
    m = re.search(pat, html)
    if m:
        ts = int(m.group(1))
        publish_time = time.strftime('%Y-%m-%d', time.localtime(ts))
        print(f'Publish time: {publish_time}')
        break
if not publish_time:
    print('Publish time: NOT FOUND')

# Verify content div exists
if 'js_content' in html:
    print('Content div: FOUND')
else:
    print('Content div: NOT FOUND - fetch may have failed')
```

**失败处理**：若 `js_content` 不存在，告知用户"抓取可能失败，微信对服务器 IP 有反爬限制"，建议用户在浏览器中打开后复制正文。

---

## Step 3: Parse Content, Images & Videos

**目标**：提取 `#js_content` div 内的正文 HTML，分离图片、视频和文本。**先替换视频占位符，再替换图片占位符**，避免 iframe 的 `data-src` 被错误识别为图片。

```python
import re

with open('wechat_article.html', 'r', encoding='utf-8') as f:
    html = f.read()

# Extract #js_content div
m = re.search(
    r'<div class="rich_media_content\s[^"]*"\s+id="js_content"[^>]*>(.*?)</div>\s*<script',
    html, re.DOTALL
)
if not m:
    m = re.search(r'id="js_content"[^>]*>(.*?)</div>\s*<(?:script|div)', html, re.DOTALL)

if m:
    content = m.group(1)
    print(f"Content length: {len(content)}")
    with open('article_content.html', 'w', encoding='utf-8') as f:
        f.write(content)
```

### 提取视频列表

在图片提取**之前**先提取视频，避免 iframe 的 `data-src` 被误判为图片。视频与图片使用独立计数器。

```python
import re
from urllib.parse import unquote

with open('article_content.html', 'r', encoding='utf-8') as f:
    content = f.read()

videos = []

# 提取所有视频（按文档顺序）
vid_idx = 0

# 1) iframe 类视频（微信原生 + 腾讯 + B站）— 按文档顺序遍历
for m in re.finditer(r'<iframe[^>]*>', content):
    iframe = m.group(0)
    # 微信内嵌视频（最高优先级判断）
    if 'video_iframe' in iframe:
        mpvid = re.search(r'data-mpvid="([^"]+)"', iframe)
        cover_raw = re.search(r'data-cover="([^"]+)"', iframe)
        if mpvid:
            # wxv_ 前缀的视频只能在微信内播放，无法通过腾讯视频 URL 在浏览器播放
            # 标记为 wechat 来源，后续采用降级方案（封面图 + 提示）
            videos.append({
                'key': f'VIDEO_{vid_idx}',
                'source': 'wechat',
                'vid': mpvid.group(1),
                'embed_url': '',  # 不生成 embed_url，采用降级方案
                'poster': unquote(cover_raw.group(1)) if cover_raw else '',
            })
            vid_idx += 1
        continue
    # 第三方 iframe
    src = re.search(r'(?:data-)?src="([^"]+)"', iframe)
    if not src:
        continue
    s = src.group(1).replace('&amp;', '&')
    if 'v.qq.com' in s:
        videos.append({'key': f'VIDEO_{vid_idx}', 'source': 'tencent', 'embed_url': s, 'poster': ''})
        vid_idx += 1
    elif 'bilibili.com' in s or 'b23.tv' in s:
        videos.append({'key': f'VIDEO_{vid_idx}', 'source': 'bilibili', 'embed_url': s, 'poster': ''})
        vid_idx += 1
    else:
        # 未知 iframe 视频 — 兜底保留，不丢弃
        videos.append({'key': f'VIDEO_{vid_idx}', 'source': 'unknown', 'embed_url': s, 'poster': ''})
        vid_idx += 1

# 2) 视频号标签（wx-open-channel-video 等）— 按文档顺序遍历
for m in re.finditer(r'<(wx-open-channel[a-z-]*|mp-common-transfer)[^>]*>', content):
    tag = m.group(0)
    attrs = dict(re.findall(r'data-([a-z-]+)="([^"]+)"', tag))
    videos.append({
        'key': f'VIDEO_{vid_idx}',
        'source': 'channels',
        'embed_url': '',
        'poster': unquote(attrs.get('thumb', attrs.get('cover', ''))),
        'attrs': attrs,
    })
    vid_idx += 1

with open('article_videos.txt', 'w') as f:
    for v in videos:
        f.write(f"{v['key']}\n")
        f.write(f"source={v['source']}\n")
        f.write(f"embed_url={v.get('embed_url','')}\n")
        f.write(f"poster={v.get('poster','')}\n")
        if v.get('vid'):
            f.write(f"vid={v['vid']}\n")
        f.write("---\n")

print(f"Total videos: {len(videos)}")
```

`article_videos.txt` 采用多行 key=value 格式，`embed_url` 中即使包含 `=` 也不会被误切：

```
VIDEO_0
source=wechat
embed_url=https://v.qq.com/iframe/player.html?vid=wxv_xxx&tiny=0&auto=0
poster=http://mmbiz.qpic.cn/sz_mmbiz_jpg/...
vid=wxv_xxx
---
```

### 提取图片列表 + 纯文本

```python
import re

with open('article_content.html', 'r', encoding='utf-8') as f:
    html = f.read()

# Extract all data-src images in order (WeChat uses data-src, not src)
images = re.findall(r'data-src="(https://mmbiz[^"]+)"', html)
print(f"Total images: {len(images)}")

# Save image list
with open('article_images.txt', 'w') as f:
    for i, url in enumerate(images):
        url = url.replace('&amp;', '&')
        f.write(f"IMAGE_{i}: {url}\n")

# ========== 占位符替换（顺序关键：视频 → 图片 → 剩余） ==========

# 1) 先把视频 iframe 替换为 [VIDEO_N] 占位符
vid_idx_ref = [0]
def replace_video_iframe(m):
    key = f"VIDEO_{vid_idx_ref[0]}"
    vid_idx_ref[0] += 1
    return f"\n[{key}]\n"

html = re.sub(r'<iframe[^>]*(?:src|data-src)=[^>]*>', replace_video_iframe, html)
html = re.sub(
    r'<(wx-open-channel[a-z-]*|mp-common-transfer)[^>]*(?:/>|>[^<]*</\1>|>)',
    replace_video_iframe, html, flags=re.DOTALL
)

# 2) 再把图片 img 替换为 [IMAGE_N] 占位符
img_idx = [0]
def replace_img(m):
    key = f"IMAGE_{img_idx[0]}"
    img_idx[0] += 1
    return f"\n[{key}]\n"

# 3) 清洗剩余 HTML
clean = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL)
clean = re.sub(r'<script[^>]*>.*?</script>', '', clean, flags=re.DOTALL)
clean = re.sub(r'<img[^>]*>', replace_img, clean)

# Convert block-level elements to newlines
for tag in ['p', 'div', 'section', 'h[1-6]', 'li', 'blockquote', 'br', 'tr']:
    clean = re.sub(f'<{tag}[^>]*>', '\n', clean, flags=re.IGNORECASE)
    clean = re.sub(f'</{tag}>', '\n', clean, flags=re.IGNORECASE)

# Strip remaining HTML tags
clean = re.sub(r'<[^>]+>', '', clean)

# Decode HTML entities
clean = clean.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"')

# Collapse whitespace
clean = re.sub(r'\n{3,}', '\n\n', clean)
clean = re.sub(r' +', ' ', clean)
clean = '\n'.join(line.strip() for line in clean.split('\n'))

with open('article_text.txt', 'w', encoding='utf-8') as f:
    f.write(clean)

print(f"Text length: {len(clean)}")
```

---

## Step 4: Optimize to Markdown

**目标**：将纯文本优化为结构化 Markdown，嵌入图片与视频链接。

### 读取素材

先 Read `article_text.txt`（全文）、`article_images.txt`（图片列表）与 `article_videos.txt`（视频列表），充分理解文章结构后再写作。

### 排版规范

**文章归因块**（紧随 H1 标题后，使用引用块格式，每行末尾加两个空格以确保换行渲染）：

```markdown
# 文章标题

> 原文：[文章标题](原始URL)  
> 公众号：公众号名称  
> 发布时间：YYYY-MM-DD
```

如某个字段在 Step 2 中未提取到，省略该行。原始 URL 使用用户提供的链接。

**内容格式**：

| 内容类型 | Markdown 格式 |
|---|---|
| 文章标题 | `# 标题`（H1，全文唯一） |
| 主要章节 | `## 章节名`（H2） |
| 子主题 | `### 子主题名`（H3） |
| 代码/命令 | ` ```bash ` 或 ` ```python ` fenced code block |
| 对比/模式/档位 | 表格（`| 列1 | 列2 |`） |
| 核心观点/小结 | `> 引用块` |
| 图片 | `![IMAGE_N](url)` 保留在对应知识点位置 |
| 嵌入视频（腾讯 / B站） | `<figure>` 包裹封面图 `<img>` + CSS 叠加半透明圆形播放按钮 `▶` + `<a target="_blank">` 链接跳转 |
| 无法嵌入的视频（微信原生 / 视频号） | `<figure>` 包裹封面图 + CSS 叠加播放按钮 `▶` + `href="javascript:void(alert('...'))"` + `<figcaption>` 提示文字 |

**标题创建规则**：
- 每个 H2/H3 标题下必须至少有一段正文或一张图片，**禁止创建空标题**
- 如果原文只是概述性列举（如"从 A、B、C 三个方面讲..."），应保持为流畅段落，不要拆成空标题
- 上下文过渡与衔接语句不得因为"看起来像标题"就拆成空章节

### 精简原则

**删除（约精简 30-35%）**：
- 口语化过渡句（"那么接下来我们看看…"、"相信大家已经…"）
- 重复的引导语、预告（"下面将详细介绍…"与后文重复）
- 末尾推荐广告、引流内容
- 无信息量的修饰性形容词堆叠

**必须保留**：
- 所有事实、数据、数字
- 核心技术观点与洞察
- 代码示例、命令语法、配置示例
- 架构类比、工程实践说明
- 所有图片（不得删减）
- 所有嵌入视频（不得删减，与图片同等优先级）
- 上下文过渡与衔接语句（不得因"看起来像标题"就拆成空章节）

### 图片与视频嵌入

使用 Python 脚本构建最终 Markdown，确保图片 URL 和视频嵌入正确插入：

```python
# Build image URL mapping
images = {}
with open('article_images.txt', 'r') as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        key, url = line.split(': ', 1)
        url = url.replace('&amp;', '&')
        images[key] = url

def img(key):
    if key in images:
        return f'![{key}]({images[key]})'
    return ''

# Build video mapping (多行 key=value 格式)
videos = {}
current_key = None
current_data = {}
with open('article_videos.txt', 'r') as f:
    for line in f:
        line = line.rstrip('\n')
        if line == '---':
            if current_key:
                videos[current_key] = current_data
            current_key = None
            current_data = {}
        elif current_key is None:
            current_key = line
        elif '=' in line:
            k, v = line.split('=', 1)
            current_data[k] = v

def video(key):
    v = videos.get(key)
    if not v:
        return ''
    embed = v.get('embed_url', '')
    poster = v.get('poster', '')
    source = v.get('source', '')

    # 无法嵌入（视频号、微信原生视频或 embed_url 为空）→ 统一视觉卡片 + alert 提示
    # wxv_ 前缀的微信原生视频无法通过腾讯视频公共 URL 在浏览器中播放
    if source in ('channels', 'wechat') or not embed:
        if poster:
            return (
                f'<figure style="margin:1em 0;display:inline-block;">\n'
                f'  <a href="javascript:void(alert(\'📹 微信视频（请在微信中查看）\'))"\n'
                f'     style="display:inline-block;position:relative;text-decoration:none;max-width:100%;">\n'
                f'    <img src="{poster}" alt="视频封面"'
                f' style="max-width:100%;border-radius:8px;display:block;" />\n'
                f'    <span style="position:absolute;top:50%;left:50%;'
                f'transform:translate(-50%,-50%);'
                f'width:64px;height:64px;background:rgba(0,0,0,0.6);'
                f'border-radius:50%;display:flex;align-items:center;'
                f'justify-content:center;font-size:28px;color:white;'
                f'line-height:1;pointer-events:none;">▶</span>\n'
                f'  </a>\n'
                f'  <figcaption style="margin-top:0.5em;color:#888;'
                f'font-size:0.9em;text-align:center;">📹 微信视频（请在微信中查看）</figcaption>\n'
                f'</figure>'
            )
        return f'[📹 {key} - 微信视频，请在微信中查看]'

    # 封面图 + 叠加播放按钮 + 链接跳转（替代无法加载的 iframe）
    if poster:
        return (
            f'<figure style="margin:1em 0;display:inline-block;">\n'
            f'  <a href="{embed}" target="_blank" rel="noopener"'
            f' style="display:inline-block;position:relative;text-decoration:none;max-width:100%;">\n'
            f'    <img src="{poster}" alt="视频封面"'
            f' style="max-width:100%;border-radius:8px;display:block;" />\n'
            f'    <span style="position:absolute;top:50%;left:50%;'
            f'transform:translate(-50%,-50%);'
            f'width:64px;height:64px;background:rgba(0,0,0,0.6);'
            f'border-radius:50%;display:flex;align-items:center;'
            f'justify-content:center;font-size:28px;color:white;'
            f'line-height:1;pointer-events:none;">▶</span>\n'
            f'  </a>\n'
            f'  <figcaption style="margin-top:0.5em;color:#888;'
            f'font-size:0.9em;text-align:center;">📹 点击播放视频</figcaption>\n'
            f'</figure>'
        )
    else:
        # 没有封面图 — 退化为文字链接
        return f'[📹 点击播放视频]({embed})'

# Build markdown content using f-string or string concatenation
# 在适当位置调用 img('IMAGE_N') 与 video('VIDEO_N')
md = f"""# Article Title

> Source attribution line

## Section 1

{img('IMAGE_0')}

Content...

{video('VIDEO_0')}

{img('IMAGE_1')}

More content...
"""

with open('output/wx-article-optimize-skill/Filename.md', 'w', encoding='utf-8') as f:
    f.write(md)
```

---

## Step 5: Save & Verify

**文件命名**：基于文章标题，去除特殊字符，空格替换为下划线，如 `Claude_Code主循环Query流程深度拆解.md`。

**保存路径**：`output/wx-article-optimize-skill/` 目录（相对于当前 workspace）。中间产物存放在 `output/wx-article-optimize-skill/tmp/<文章标题>/`。

**呈现**：调用 `present_files` 工具将最终文件展示给用户。

**清理临时文件**：MD 文件保存并验证完成后，删除 `output/wx-article-optimize-skill/tmp/<文章标题>/` 下的 `wechat_article.html` 和 `article_content.html`，并清理内容为空的 txt 文件（如 `article_videos.txt` 在无视频时会是空文件）；保留有内容的 txt 文件（`article_images.txt`、`article_videos.txt`、`article_text.txt`）以备后续查阅或调试。

```python
import os, glob
tmp_dir = 'output/wx-article-optimize-skill/tmp/<文章标题>'
for f in glob.glob(os.path.join(tmp_dir, '*.txt')):
    if os.path.getsize(f) == 0:
        os.remove(f)
```

---

## Pitfalls

- **微信验证页**：若 UA 不含 `MicroMessenger`，微信会返回"环境异常"验证页而非正文。必须使用规定 UA。
- **`&amp;` 实体未还原**：微信 HTML 中图片 URL 的 `&` 被编码为 `&amp;`，必须在保存前还原，否则图片无法加载。
- **`#js_content` 不存在**：说明抓取失败，不要强行解析，应告知用户并建议在浏览器中手动复制。
- **超大文章（HTML > 1MB）**：文本提取后必须先 Read 全文再重构，不要凭片段猜测结构。
- **图片顺序错位**：图片占位符 `[IMAGE_N]` 必须与提取时的顺序一致，否则图文不匹配。
- **删除过多内容**：精简目标是 30-35%，不得删除核心论点或数据。
- **视频占位符顺序**：`[VIDEO_N]` 和 `[IMAGE_N]` 共享同一文本流，占位符编号必须与提取顺序一致，否则图文 / 视文错位。视频占位符替换**必须**在图片占位符替换之前执行。
- **视频呈现统一采用 `<figure>` + 封面图 + 播放按钮叠加方案**：所有视频类型（可嵌入 / 微信原生 / 视频号）均使用相同的视觉卡片结构。区别在于 `href`：可嵌入视频指向视频链接（`target="_blank"` 跳转）；降级视频使用 `javascript:void(alert('📹 微信视频（请在微信中查看）'))` 弹出提示。如渲染器剥离内联 CSS，封面图仍可见，叠加效果丢失。如渲染器剥离 `javascript:` 协议，alert 失效但视觉卡片仍完整。
- **微信原生视频（wxv_ 前缀）与视频号降级处理**：`wxv_` 前缀的视频是微信原生视频，只能在微信环境内播放，无法通过腾讯视频公共 URL 在浏览器中播放（iframe 黑屏，标准页 404）。视频号同样无法在微信外嵌入。这两类视频采用与可嵌入视频一致的视觉卡片方案（封面图 + 播放按钮叠加），点击播放按钮通过 `javascript:void(alert('📹 微信视频（请在微信中查看）'))` 弹出提示，不跳转。如渲染器剥离 `javascript:` 协议，播放按钮可视化仍保留，仅 alert 失效。

---

## Verification

完成 Step 5 后，执行以下检查：

1. **图片数量**：最终 .md 文件中 `![IMAGE_` 出现次数 ≥ 原文 `data-src` 图片数量（允许因布局调整略有差异，不得少超过 2 张）。
2. **文件完整性**：文件大小 > 0，且存在 H1 标题行（`# ` 开头）。
3. **归因块**：H1 标题后存在引用块（`> 原文：`），包含文章链接、公众号名称、发布时间中的至少一项。
4. **结构完整性**：H2 章节数量 ≥ 3（长文章应有清晰分层）。
5. **图片可访问性**：抽检第一个图片 URL，确认 `&amp;` 已被替换为 `&`。
6. **视频数量**：最终 .md 文件中 `<figure` 出现次数加上 `📹` 链接数 ≥ 原文视频数（不得少）。若原文无视频，本项自动通过。
7. **空标题检查**：不得存在连续两个标题之间没有任何正文或图片的情况（即空章节）。如有，将空标题还原为正文段落。
