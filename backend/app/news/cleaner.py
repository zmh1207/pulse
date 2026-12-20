"""文本清洗：HTML 去标签、噪点模板剔除、空白归一、标题/正文拆分、时间与代码规范化。"""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))

_TAG = re.compile(r"<[^>]+>")
_BR = re.compile(r"<br\s*/?>|</p>|</div>", re.I)
_WS = re.compile(r"[\s\u3000]+")
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_PUNCT = re.compile(r"[\s\W_]+", re.UNICODE)

# 金融噪点模板：转载尾巴、免责声明、引流话术
NOISE_PATTERNS = [
    re.compile(r"[（(]\s*文章来源[:：][^）)]*[）)]"),
    re.compile(r"[（(]\s*来源[:：][^）)]{0,20}[）)]\s*$"),
    re.compile(r"免责声明[:：].*$", re.S),
    re.compile(r"风险提示[:：].*不构成投资建议[。！!]?", re.S),
    re.compile(r"点击(?:此处)?查看原文.*$", re.S),
    re.compile(r"原标题[:：]\s*"),
    re.compile(r"本文(?:转载|来源)自[^。\n]{0,40}[。]?"),
]


def strip_html(raw: str | None) -> str:
    """去掉标签与实体，保留可读换行结构。"""
    if not raw:
        return ""
    s = _BR.sub("\n", raw)
    s = _TAG.sub("", s)
    s = html.unescape(s)
    s = _INVISIBLE.sub("", s).replace("\u00a0", " ")
    lines = [_WS.sub(" ", ln).strip() for ln in s.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def strip_noise(text: str) -> str:
    """剔除免责声明、转载尾巴等固定废话。"""
    out = text or ""
    for pat in NOISE_PATTERNS:
        out = pat.sub("", out)
    return out


def clean_text(raw: str | None) -> str:
    """完整清洗：脱标签 → 去噪点 → 空白归一。"""
    text = strip_noise(strip_html(raw))
    text = _WS.sub(" ", text.replace("\n", " ")).strip()
    return text.strip(" ，、；：|")


def split_title_body(raw: str | None) -> tuple[str, str]:
    """把「【标题】正文」或「首句。后文」拆成标题与正文。"""
    text = strip_html(raw)
    if not text:
        return "", ""
    m = re.match(r"^[【\[〈]([^】\]〉]{2,80})[】\]〉]\s*(.*)$", text, re.S)
    if m:
        return clean_text(m.group(1)), clean_text(m.group(2))
    first, _, rest = text.partition("\n")
    if 0 < len(first) <= 40 and rest.strip():
        return clean_text(first), clean_text(rest)
    m2 = re.match(r"^(.{6,40}?)[。！？；!?;]", text)
    if m2:
        return clean_text(m2.group(1)), clean_text(text[m2.end():])
    return clean_text(text[:40]), clean_text(text)


def summarize(text: str | None, limit: int = 200) -> str:
    t = _WS.sub(" ", strip_html(text or "")).strip()
    if len(t) <= limit:
        return t
    return t[:limit].rstrip("，、；：,;: ") + "…"


def hash_key(text: str | None) -> str:
    """近似去重用的归一化文本：小写、去标点与空白。"""
    if not text:
        return ""
    return _PUNCT.sub("", strip_html(text).lower())


def is_noise(title: str) -> bool:
    t = (title or "").strip()
    if len(t) < 4:
        return True
    return t in {"公告", "提示", "免责声明"}


def normalize_time(value: str | datetime | None) -> str:
    """统一成 YYYY-MM-DD HH:MM（北京时间）。"""
    if value is None or value == "":
        return datetime.now(CST).strftime("%Y-%m-%d %H:%M")
    if isinstance(value, datetime):
        dt = value
    else:
        s = str(value).strip()
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})", s)
        if m:
            dt = datetime(*(int(g) for g in m.groups()), tzinfo=CST)
        else:
            m2 = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
            if not m2:
                return datetime.now(CST).strftime("%Y-%m-%d %H:%M")
            y, mo, d = (int(g) for g in m2.groups())
            dt = datetime(y, mo, d, 0, 0, tzinfo=CST)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=CST)
    return dt.astimezone(CST).strftime("%Y-%m-%d %H:%M")


def normalize_code(symbol: str | None) -> str:
    """SH600519 / 600519.SH / sh600519 → 600519；无法识别返回空串。"""
    if not symbol:
        return ""
    m = re.search(r"(\d{6})", str(symbol))
    return m.group(1) if m else ""