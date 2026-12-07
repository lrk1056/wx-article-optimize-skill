#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""微信公众号文章流水线：抓取、解析、渲染、校验。

只依赖 Python 3.9+ 标准库。

用法：
    python3 wechat_article.py fetch <URL> --out <任务目录>
    python3 wechat_article.py extract <任务目录> [--source-url <URL>]
    python3 wechat_article.py render <任务目录> <草稿.md> --out <成稿.md>
    python3 wechat_article.py validate <任务目录> <成稿.md> [--keep-intermediates]
    python3 wechat_article.py cleanup <任务目录>
"""

import argparse
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import unquote, quote
from urllib.request import Request, urlopen

UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 "
    "MicroMessenger/8.0.43(0x18002b2d) NetType/WIFI Language/zh_CN"
)

ATTR_DQ = re.compile(r'([\w:-]+)\s*=\s*"([^"]*)"')
ATTR_SQ = re.compile(r"([\w:-]+)\s*=\s*'([^']*)'")
TOKEN_RE = re.compile(r"\{\{(IMAGE|VIDEO)_(\d+)\}\}")
ANCHOR_RE = re.compile(r"<a\b([^>]*)>(.*?)</a\s*>", re.I | re.S)
LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\((https?://[^)\s]+)\)")
AD_MARKERS = (
    "点击下方卡片",
    "扫码关注",
    "长按识别",
    "关注公众号",
    "关注微信公众号",
    "往期推荐",
    "推荐阅读",
    "商务合作",
    "广告合作",
)
FENCE_RE = re.compile(r"^\s*```")
H_TAG_RE = re.compile(r"</?(?:p|div|section|article|h[1-6]|li|blockquote|tr|table)\b[^>]*>", re.I)
BR_RE = re.compile(r"<br\s*/?>", re.I)
DROP_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1\s*>", re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")

BLOCK_TAGS = ("p", "div", "section", "article", "h1", "h2", "h3", "h4",
              "h5", "h6", "li", "blockquote", "tr", "table")


# ---------------------------------------------------------------- 基础工具

def die(message, code=1):
    print("ERROR: " + message, file=sys.stderr)
    sys.exit(code)


def read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_text(path, content):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def write_json(path, data):
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def load_json(path):
    return json.loads(read_text(path))


def unique_path(parent, name):
    """返回不冲突的目标路径，保留原文件名并追加 (2)、(3)。"""
    candidate = os.path.join(parent, name)
    if not os.path.exists(candidate):
        return candidate
    stem, ext = os.path.splitext(name)
    index = 2
    while True:
        candidate = os.path.join(parent, "%s (%d)%s" % (stem, index, ext))
        if not os.path.exists(candidate):
            return candidate
        index += 1


def move_to_trash(path):
    """把目录移入系统回收站；优先使用 send2trash，缺失时回退到平台实现。"""
    target = os.path.abspath(path)
    if not os.path.isdir(target):
        raise RuntimeError("不是目录：%s" % target)

    try:
        from send2trash import send2trash  # 可选依赖，存在时优先使用
    except ImportError:
        send2trash = None
    if send2trash is not None:
        send2trash(target)
        return target

    if sys.platform == "darwin":
        trash = os.path.expanduser("~/.Trash")
        os.makedirs(trash, exist_ok=True)
        destination = unique_path(trash, os.path.basename(target))
        shutil.move(target, destination)
        return destination

    if sys.platform.startswith("linux"):
        for command in (["gio", "trash", target], ["trash-put", target]):
            try:
                result = subprocess.run(command, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, check=False)
            except FileNotFoundError:
                continue
            if result.returncode == 0:
                return target

        data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        files_dir = os.path.join(data_home, "Trash", "files")
        info_dir = os.path.join(data_home, "Trash", "info")
        os.makedirs(files_dir, exist_ok=True)
        os.makedirs(info_dir, exist_ok=True)
        destination = unique_path(files_dir, os.path.basename(target))
        info_path = os.path.join(info_dir, os.path.basename(destination) + ".trashinfo")
        write_text(info_path, "[Trash Info]\nPath=%s\nDeletionDate=%s\n" % (
            quote(target), time.strftime("%Y-%m-%dT%H:%M:%S")))
        shutil.move(target, destination)
        return destination

    raise RuntimeError("当前平台无法访问系统回收站，请安装 send2trash 或使用 --keep-intermediates。")


def trash_task_dir(task_dir):
    try:
        destination = move_to_trash(task_dir)
    except Exception as exc:
        print("WARN: 中间产物未能移入回收站：%s" % exc, file=sys.stderr)
        return False
    print("中间产物已移入回收站：%s" % destination)
    parent = os.path.dirname(os.path.abspath(task_dir))
    if os.path.basename(parent) == "tmp" and os.path.isdir(parent) and not os.listdir(parent):
        os.rmdir(parent)
        print("已移除空目录：%s" % parent)
    return True


def attr_url(value):
    """保留 URL 中的 &，只转义会破坏属性的字符。"""
    return (value or "").replace('"', "%22").replace("<", "%3C").replace(">", "%3E")


def parse_attrs(tag):
    """解析标签属性，双引号优先，兼容单引号。"""
    attrs = {}
    for match in ATTR_DQ.finditer(tag):
        attrs[match.group(1).lower()] = html_lib.unescape(match.group(2))
    for match in ATTR_SQ.finditer(tag):
        attrs.setdefault(match.group(1).lower(), html_lib.unescape(match.group(2)))
    return attrs


def first_match(patterns, text):
    for pattern in patterns:
        match = re.search(pattern, text, re.S)
        if match:
            value = match.group(1)
            return value
    return ""


def clean_inline(value):
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", "", value)
    return html_lib.unescape(value).strip()


# ---------------------------------------------------------------- 抓取

def cmd_fetch(args):
    os.makedirs(args.out, exist_ok=True)
    target = os.path.join(args.out, "wechat_article.html")
    request = Request(
        args.url,
        headers={
            "User-Agent": UA,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    try:
        with urlopen(request, timeout=args.timeout) as response:
            raw = response.read()
    except Exception as exc:  # 网络错误交给调用方处理
        die("抓取失败：%s" % exc)

    text = raw.decode("utf-8", "replace")
    write_text(target, text)
    meta = {
        "source_url": args.url,
        "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "bytes": len(raw),
        "content_div": "js_content" in text,
        "path": target,
    }
    write_json(os.path.join(args.out, "fetch.json"), meta)
    print(json.dumps(meta, ensure_ascii=False, indent=2))

    if "js_content" not in text:
        print("WARN: 未找到 #js_content，可能抓到了验证页。请确认链接公开可访问，"
              "或改用浏览器打开后复制正文。", file=sys.stderr)
        return 3
    if len(raw) < 10240:
        print("WARN: 页面小于 10KB，内容可能不完整，请检查正文。", file=sys.stderr)
    return 0


# ---------------------------------------------------------------- 解析

def find_content_div(page):
    """按 div 嵌套深度截取 #js_content 内部 HTML。"""
    opening = re.search(r"<div\b[^>]*\bid\s*=\s*[\"']js_content[\"'][^>]*>", page, re.I)
    if not opening:
        return None
    start = opening.end()
    depth = 1
    for tag in re.finditer(r"<div\b[^>]*>|</div\s*>", page[start:], re.I):
        if tag.group(0).lower().startswith("</"):
            depth -= 1
            if depth == 0:
                return page[start:start + tag.start()]
        else:
            depth += 1
    return None


def extract_metadata(page, source_url):
    title = first_match([
        r'var\s+msg_title\s*=\s*"(.*?)"',
        r'property\s*=\s*"og:title"\s+content\s*=\s*"(.*?)"',
        r'content\s*=\s*"(.*?)"\s+property\s*=\s*"og:title"',
        r"<title[^>]*>(.*?)</title>",
    ], page)
    account = first_match([
        r'var\s+nickname\s*=\s*htmlDecode\("(.*?)"\)',
        r'var\s+nickname\s*=\s*"(.*?)"',
        r'<meta\s+name="author"\s+content="(.*?)"',
        r'<meta\s+property="og:article:author"\s+content="(.*?)"',
        r'var\s+author\s*=\s*"(.*?)"',
        r'id="js_author_name_text">(.*?)<',
        r'id="js_name"[^>]*>\s*(.*?)\s*<',
    ], page)

    publish_time = ""
    raw_time = first_match([
        r'var\s+ct\s*=\s*"(\d+)"',
        r'var\s+publish_time\s*=\s*"(\d+)"',
        r'"create_time"\s*:\s*"?(\d+)"?',
    ], page)
    if raw_time:
        try:
            publish_time = time.strftime("%Y-%m-%d", time.localtime(int(raw_time)))
        except (ValueError, OSError):
            publish_time = ""

    return {
        "title": clean_inline(title),
        "account": clean_inline(account),
        "publish_time": publish_time,
        "source_url": source_url,
    }


def scan_media(content):
    """按文档顺序收集图片与视频；图片、视频各自独立编号。"""
    items = []

    for match in re.finditer(r"<img\b[^>]*>", content, re.I):
        attrs = parse_attrs(match.group(0))
        url = (attrs.get("data-src") or attrs.get("src") or "").strip()
        if not url or url.startswith("data:"):
            continue
        style = attrs.get("style", "")
        width_match = re.search(r"width:\s*(\d+)px", style, re.I)
        try:
            width = int(width_match.group(1)) if width_match else 0
        except ValueError:
            width = 0
        try:
            ratio = float(attrs.get("data-ratio") or 0)
        except ValueError:
            ratio = 0.0
        items.append({
            "kind": "image",
            "start": match.start(),
            "end": match.end(),
            "url": url,
            "ratio": ratio,
            "width": width,
            "alt": attrs.get("alt", ""),
        })

    for match in re.finditer(r"<iframe\b[^>]*>", content, re.I):
        tag = match.group(0)
        attrs = parse_attrs(tag)
        closing = re.compile(r"</iframe\s*>", re.I).search(content, match.end())
        end = closing.end() if closing else match.end()
        src = (attrs.get("data-src") or attrs.get("src") or "").strip()

        if "video_iframe" in tag or attrs.get("data-mpvid"):
            items.append({
                "kind": "video",
                "source": "wechat",
                "start": match.start(),
                "end": end,
                "vid": attrs.get("data-mpvid", ""),
                "embed_url": "",
                "poster": unquote(attrs.get("data-cover", "")),
            })
        elif src:
            if "v.qq.com" in src:
                source = "tencent"
            elif "bilibili.com" in src or "b23.tv" in src:
                source = "bilibili"
            else:
                source = "unknown"
            items.append({
                "kind": "video",
                "source": source,
                "start": match.start(),
                "end": end,
                "vid": "",
                "embed_url": src,
                "poster": "",
            })

    channel_re = re.compile(r"<(wx-open-channel[a-z-]*|mp-common-transfer)\b[^>]*>", re.I)
    for match in channel_re.finditer(content):
        name = match.group(1)
        closing = re.compile(r"</%s\s*>" % re.escape(name), re.I).search(content, match.end())
        end = closing.end() if closing else match.end()
        attrs = parse_attrs(match.group(0))
        items.append({
            "kind": "video",
            "source": "channels",
            "start": match.start(),
            "end": end,
            "vid": "",
            "embed_url": "",
            "poster": unquote(attrs.get("data-thumb") or attrs.get("data-cover") or ""),
        })

    items.sort(key=lambda item: item["start"])
    image_index = 0
    video_index = 0
    for item in items:
        if item["kind"] == "image":
            item["key"] = "IMAGE_%d" % image_index
            image_index += 1
        else:
            item["key"] = "VIDEO_%d" % video_index
            video_index += 1
    return items


def convert_anchors(content):
    """把正文内的 <a href> 转为 Markdown 链接；包裹图片的链接保留图片。"""
    def repl(match):
        attrs = parse_attrs("<a " + match.group(1) + ">")
        href = (attrs.get("href") or attrs.get("data-link") or "").strip()
        if not re.match(r"https?://", href, re.I):
            return match.group(0)
        inner = match.group(2)
        if re.search(r"<img\b|\{\{(?:IMAGE|VIDEO)_\d+\}\}", inner, re.I):
            return inner
        text = clean_inline(inner)
        if not text:
            return inner
        text = re.sub(r"\s+", " ", text).replace("[", "\\[").replace("]", "\\]")
        return "[%s](%s)" % (text, href)
    return ANCHOR_RE.sub(repl, content)


def extract_links(text):
    """收集正文中的 Markdown 链接，按 URL 去重。"""
    links = []
    seen = set()
    for match in LINK_RE.finditer(text):
        url = match.group(2)
        if url in seen:
            continue
        seen.add(url)
        links.append({"text": match.group(1), "url": url})
    return links


def safe_dirname(title, limit=60):
    name = html_lib.unescape(re.sub(r"<[^>]+>", "", title or ""))
    name = re.sub(r'[\\/:*?"<>|，。！？；：、（）()【】《》“”‘’·…—\r\n\t]+', " ", name)
    name = re.sub(r"\s+", "_", name)
    name = re.sub(r"_+", "_", name).strip("._ ")
    if len(name) > limit:
        name = name[:limit].rstrip("._ ")
    return name or "wechat-article"


def maybe_rename_task_dir(task_dir, title, disabled=False):
    """时间戳目录按文章标题重命名；重名时追加序号。"""
    if disabled:
        return task_dir
    base = os.path.basename(os.path.abspath(task_dir))
    if not re.fullmatch(r"\d{8}-\d{6}", base):
        return task_dir
    parent = os.path.dirname(os.path.abspath(task_dir))
    target = os.path.join(parent, safe_dirname(title))
    if os.path.abspath(target) == os.path.abspath(task_dir):
        return task_dir
    candidate = target
    suffix = 2
    while os.path.exists(candidate):
        candidate = "%s-%d" % (target, suffix)
        suffix += 1
    os.rename(task_dir, candidate)
    return candidate


def renumber_items(items):
    image_index = 0
    video_index = 0
    for item in items:
        if item["kind"] == "image":
            item["key"] = "IMAGE_%d" % image_index
            image_index += 1
        else:
            item["key"] = "VIDEO_%d" % video_index
            video_index += 1


def detect_ads(items, text, content):
    """识别文末广告/关注卡片图片，返回 {key: 原因} 与广告区起始位置。"""
    ads = {}
    if not items:
        return ads, None

    strong_markers = ("点击下方卡片", "扫码关注", "长按识别")
    weak_markers = tuple(marker for marker in AD_MARKERS if marker not in strong_markers)

    zone = None
    for marker in strong_markers:
        index = text.find(marker, int(len(text) * 0.25))
        if index != -1:
            zone = index if zone is None else min(zone, index)
    if zone is None:
        for marker in weak_markers:
            index = text.find(marker, int(len(text) * 0.7))
            if index != -1:
                zone = index if zone is None else min(zone, index)

    profile_pos = content.lower().find("<mp-common-profile")
    if profile_pos == -1:
        profile_pos = content.lower().find("profile_iframe")
    if 0 <= profile_pos < len(content) * 0.6:
        profile_pos = -1

    for item in items:
        if item["kind"] != "image":
            continue
        token = "{{%s}}" % item["key"]
        position = text.find(token)
        if position == -1:
            continue
        if (zone is not None and position >= zone) or (profile_pos >= 0 and item["start"] >= profile_pos):
            ads[item["key"]] = "tail-ad-zone"
        elif (position >= len(text) * 0.85 and item.get("ratio", 0) >= 1.2
              and 0 < item.get("width", 0) <= 240):
            ads[item["key"]] = "tail-qr-card"
    return ads, zone


def build_plain_text(content, items):
    """把媒体替换为占位符，再转换链接并剥离 HTML，得到用于写作的纯文本。"""
    body = content
    for item in sorted(items, key=lambda value: value["start"], reverse=True):
        body = body[:item["start"]] + "\n{{%s}}\n" % item["key"] + body[item["end"]:]

    body = convert_anchors(body)
    body = DROP_RE.sub("", body)
    body = BR_RE.sub("\n", body)
    body = H_TAG_RE.sub("\n", body)
    body = TAG_RE.sub("", body)
    body = html_lib.unescape(body)
    body = body.replace("\u200b", "").replace("\xa0", " ")

    lines = [line.strip() for line in body.splitlines()]
    lines = [line for line in lines if line]
    return "\n".join(lines) + "\n"


def write_video_list(path, videos):
    blocks = []
    for video in videos:
        lines = [video["key"], "source=" + video.get("source", "")]
        lines.append("embed_url=" + video.get("embed_url", ""))
        lines.append("poster=" + video.get("poster", ""))
        if video.get("vid"):
            lines.append("vid=" + video["vid"])
        blocks.append("\n".join(lines))
    write_text(path, "\n---\n".join(blocks) + ("\n" if blocks else ""))


def cmd_extract(args):
    task_dir = args.task_dir
    html_path = os.path.join(task_dir, "wechat_article.html")
    if not os.path.isfile(html_path):
        die("找不到 %s，请先执行 fetch。" % html_path)

    page = read_text(html_path)
    content = find_content_div(page)
    if content is None:
        die("未找到 #js_content 正文容器，抓取可能失败或文章不可访问。", 2)

    source_url = args.source_url
    if not source_url:
        fetch_meta = os.path.join(task_dir, "fetch.json")
        if os.path.isfile(fetch_meta):
            source_url = load_json(fetch_meta).get("source_url", "")

    meta = extract_metadata(page, source_url)
    items = scan_media(content)
    text_all = build_plain_text(content, items)
    ads, ad_zone = detect_ads(items, text_all, content)
    if args.keep_ads:
        ads = {}
    ad_records = [{
        "key": item["key"],
        "url": item["url"],
        "reason": ads[item["key"]],
    } for item in items if item["key"] in ads]

    kept = [item for item in items if item["key"] not in ads]
    renumber_items(kept)
    images = [item for item in kept if item["kind"] == "image"]
    videos = [item for item in kept if item["kind"] == "video"]
    text = build_plain_text(content, kept)

    if ads and ad_zone is not None:
        cut = len(text)
        tail_start = int(len(text) * 0.6)
        for marker in AD_MARKERS:
            index = text.find(marker, tail_start)
            if index != -1:
                cut = min(cut, index)
        if cut < len(text):
            text = text[:cut].rstrip() + "\n"

    links = extract_links(text)

    write_text(os.path.join(task_dir, "article_content.html"), content)
    write_text(
        os.path.join(task_dir, "article_images.txt"),
        "".join("%s: %s\n" % (item["key"], item["url"]) for item in images),
    )
    write_video_list(os.path.join(task_dir, "article_videos.txt"), videos)
    write_text(os.path.join(task_dir, "article_text.txt"), text)

    assets = {
        "title": meta["title"],
        "account": meta["account"],
        "publish_time": meta["publish_time"],
        "source_url": meta["source_url"],
        "images": [{"key": item["key"], "url": item["url"]} for item in images],
        "videos": [{
            "key": item["key"],
            "source": item["source"],
            "embed_url": item["embed_url"],
            "poster": item["poster"],
            "vid": item["vid"],
        } for item in videos],
        "ads": ad_records,
        "links": links,
        "stats": {
            "images": len(images),
            "videos": len(videos),
            "ad_images": len(ad_records),
            "links": len(links),
            "text_chars": len(text),
        },
    }
    write_json(os.path.join(task_dir, "assets.json"), assets)

    new_task_dir = maybe_rename_task_dir(task_dir, meta["title"], args.no_rename)
    if os.path.abspath(new_task_dir) != os.path.abspath(task_dir):
        fetch_path = os.path.join(new_task_dir, "fetch.json")
        if os.path.isfile(fetch_path):
            fetch_meta = load_json(fetch_path)
            fetch_meta["task_dir"] = new_task_dir
            fetch_meta["path"] = os.path.join(new_task_dir, "wechat_article.html")
            write_json(fetch_path, fetch_meta)

    summary = {
        "title": meta["title"],
        "account": meta["account"],
        "publish_time": meta["publish_time"],
        "images": len(images),
        "videos": len(videos),
        "ad_images": len(ad_records),
        "links": len(links),
        "text_chars": len(text),
        "task_dir": new_task_dir,
        "renamed": os.path.abspath(new_task_dir) != os.path.abspath(task_dir),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not text.strip():
        print("WARN: 正文为空，请检查抓取结果。", file=sys.stderr)
        return 3
    return 0


# ---------------------------------------------------------------- 渲染

def video_block(video):
    key = video["key"]
    poster = video.get("poster") or ""
    embed = video.get("embed_url") or ""
    degraded = video.get("source") in ("channels", "wechat") or not embed

    if degraded:
        href = "javascript:void(alert('📹 微信视频（请在微信中查看）'))"
        caption = "📹 微信视频（请在微信中查看）"
        target = ""
    else:
        href = embed
        caption = "📹 点击播放视频"
        target = ' target="_blank" rel="noopener"'

    if not poster:
        if degraded:
            return "[📹 %s - 微信视频，请在微信中查看]" % key
        return "[📹 %s - 点击播放视频](%s)" % (key, embed)

    return (
        '<figure data-video="%s" style="margin:1em 0;display:inline-block;">\n'
        '  <a href="%s"%s\n'
        '     style="display:inline-block;position:relative;text-decoration:none;max-width:100%%;">\n'
        '    <img src="%s" alt="视频封面" style="max-width:100%%;border-radius:8px;display:block;" />\n'
        '    <span style="position:absolute;top:50%%;left:50%%;transform:translate(-50%%,-50%%);'
        'width:64px;height:64px;background:rgba(0,0,0,0.6);border-radius:50%%;'
        'display:flex;align-items:center;justify-content:center;font-size:28px;color:white;'
        'line-height:1;pointer-events:none;">▶</span>\n'
        '  </a>\n'
        '  <figcaption style="margin-top:0.5em;color:#888;font-size:0.9em;text-align:center;">'
        '%s</figcaption>\n'
        '</figure>'
    ) % (
        attr_url(key),
        attr_url(href),
        target,
        attr_url(poster),
        caption,
    )


def cmd_render(args):
    assets_path = os.path.join(args.task_dir, "assets.json")
    if not os.path.isfile(assets_path):
        die("找不到 %s，请先执行 extract。" % assets_path)
    if not os.path.isfile(args.draft):
        die("找不到草稿 %s。" % args.draft)

    assets = load_json(assets_path)
    draft = read_text(args.draft)

    for image in assets.get("images", []):
        draft = draft.replace(
            "{{%s}}" % image["key"],
            "![%s](%s)" % (image["key"], image["url"]),
        )
    for video in assets.get("videos", []):
        draft = draft.replace("{{%s}}" % video["key"], video_block(video))

    write_text(args.out, draft)
    leftover = sorted(set(TOKEN_RE.findall(draft)))
    print("已渲染：%s" % args.out)
    print("图片 %d 张，视频 %d 个" % (
        len(assets.get("images", [])), len(assets.get("videos", []))))
    if leftover:
        print("WARN: 仍有未替换占位符：%s" % ", ".join(
            "{{%s_%s}}" % item for item in leftover), file=sys.stderr)
        return 3
    return 0


# ---------------------------------------------------------------- 校验

def strip_fenced(text):
    kept = []
    in_fence = False
    for line in text.splitlines():
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            kept.append(line)
    return "\n".join(kept)


def heading_check(body):
    errors = []
    h1 = []
    h2_count = 0
    current = None
    has_content = False
    in_fence = False
    for line in body.splitlines():
        if FENCE_RE.match(line):
            in_fence = not in_fence
            has_content = True
            continue
        if in_fence:
            has_content = True
            continue
        if re.match(r"^#\s+\S", line):
            h1.append(line)
            continue
        heading = re.match(r"^(#{2,3})\s+(.+)$", line)
        if heading:
            if current and not has_content:
                errors.append("空章节：%s" % current)
            current = heading.group(2).strip()
            if heading.group(1) == "##":
                h2_count += 1
            has_content = False
            continue
        if line.strip():
            has_content = True
    if current and not has_content:
        errors.append("空章节：%s" % current)

    if len(h1) == 0:
        errors.append("缺少 H1 标题（# 标题）。")
    elif len(h1) > 1:
        errors.append("存在多个 H1 标题：%d 个。" % len(h1))
    return errors, h2_count, len(h1)


def cmd_validate(args):
    assets_path = os.path.join(args.task_dir, "assets.json")
    if not os.path.isfile(assets_path):
        die("找不到 %s，请先执行 extract。" % assets_path)
    if not os.path.isfile(args.file):
        die("找不到成稿 %s。" % args.file)

    assets = load_json(assets_path)
    body = read_text(args.file)
    checks = []
    errors = []
    warnings = []

    if not body.strip():
        errors.append("成稿为空。")

    visible = strip_fenced(body)

    heading_errors, h2_count, _ = heading_check(body)
    errors.extend(heading_errors)

    attribution = [line for line in visible.splitlines()[:15]
                   if re.match(r"^>\s*原文\s*[:：]", line.strip())]
    if not attribution:
        errors.append("H1 后缺少 `> 原文：` 归因块。")

    expected_images = {item["key"] for item in assets.get("images", [])}
    found_images = set(re.findall(r"!\[(IMAGE_\d+)\]", visible))
    missing_images = sorted(expected_images - found_images, key=lambda k: int(k.split("_")[1]))
    if missing_images:
        errors.append("缺少图片：%s" % ", ".join(missing_images))
        checks.append("图片 %d/%d" % (len(expected_images & found_images), len(expected_images)))
    else:
        checks.append("图片 %d/%d" % (len(expected_images), len(expected_images)))

    expected_videos = {item["key"] for item in assets.get("videos", [])}
    found_videos = set(re.findall(r'data-video="(VIDEO_\d+)"', visible))
    found_videos |= set(re.findall(r"📹\s*(VIDEO_\d+)", visible))
    missing_videos = sorted(expected_videos - found_videos, key=lambda k: int(k.split("_")[1]))
    if missing_videos:
        errors.append("缺少视频：%s" % ", ".join(missing_videos))
    checks.append("视频 %d/%d" % (len(expected_videos & found_videos), len(expected_videos)))

    expected_links = assets.get("links", [])
    missing_links = [item["url"] for item in expected_links if item["url"] not in visible]
    if missing_links:
        errors.append("丢失超链接：%s" % ", ".join(missing_links[:5]))
    checks.append("链接 %d/%d" % (
        len(expected_links) - len(missing_links), len(expected_links)))

    leftover = sorted(set(TOKEN_RE.findall(visible)))
    if leftover:
        errors.append("仍有未替换占位符：%s" % ", ".join(
            "{{%s_%s}}" % item for item in leftover))

    encoded = re.search(r"\]\([^)\s]*&amp;|src=\"[^\"]*&amp;", visible)
    if encoded:
        errors.append("URL 中存在未还原的 `&amp;`。")

    if h2_count < 3:
        warnings.append("H2 章节仅 %d 个，长文建议至少 3 个。" % h2_count)

    for check in checks:
        print("· " + check)
    for warning in warnings:
        print("WARN: " + warning, file=sys.stderr)
    for error in errors:
        print("ERROR: " + error, file=sys.stderr)

    if errors:
        print("FAIL: %d 项未通过" % len(errors), file=sys.stderr)
        return 1
    print("PASS: 结构与媒体检查通过")
    if args.keep_intermediates:
        print("中间产物已保留：%s" % args.task_dir)
    else:
        trash_task_dir(args.task_dir)
    return 0


def cmd_cleanup(args):
    return 0 if trash_task_dir(args.task_dir) else 1


# ---------------------------------------------------------------- 入口

def build_parser():
    parser = argparse.ArgumentParser(
        prog="wechat_article.py",
        description="微信公众号文章抓取、解析、渲染与校验（仅标准库）。",
    )
    parser.add_argument("--version", action="version", version="1.0.0")
    subparsers = parser.add_subparsers(dest="command", required=True)

    fetch = subparsers.add_parser("fetch", help="用 MicroMessenger UA 抓取文章 HTML")
    fetch.add_argument("url")
    fetch.add_argument("--out", required=True, help="任务目录")
    fetch.add_argument("--timeout", type=int, default=30)
    fetch.set_defaults(func=cmd_fetch)

    extract = subparsers.add_parser("extract", help="提取元数据、正文、图片、视频")
    extract.add_argument("task_dir")
    extract.add_argument("--source-url", default="", help="覆盖 fetch.json 中的原文链接")
    extract.add_argument("--keep-ads", action="store_true", help="保留文末广告/关注卡片图片")
    extract.add_argument("--no-rename", action="store_true", help="不按文章标题重命名任务目录")
    extract.set_defaults(func=cmd_extract)

    render = subparsers.add_parser("render", help="把草稿中的媒体占位符渲染为最终 Markdown")
    render.add_argument("task_dir")
    render.add_argument("draft")
    render.add_argument("--out", required=True)
    render.set_defaults(func=cmd_render)

    validate = subparsers.add_parser("validate", help="校验成稿结构与媒体完整性")
    validate.add_argument("task_dir")
    validate.add_argument("file")
    validate.add_argument("--keep-intermediates", action="store_true",
                          help="校验通过后保留任务目录")
    validate.set_defaults(func=cmd_validate)

    cleanup = subparsers.add_parser("cleanup", help="把任务目录移入系统回收站")
    cleanup.add_argument("task_dir")
    cleanup.set_defaults(func=cmd_cleanup)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
