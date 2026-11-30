"""Optional translation through a LibreTranslate-compatible HTTP endpoint.

The app ships no API keys and stays offline unless the user configures a
service URL.  Only the standard library is used so no dependency is added.
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request

MAX_CHUNK = 4000
USER_AGENT = "MiaoQuOCR/1.1"


class TranslateError(Exception):
    """A translation request failed; the message is shown to the user."""


def translate(text: str, target: str, url: str, api_key: str = "", timeout: float = 15.0) -> str:
    """Translate ``text`` into ``target`` with a LibreTranslate-style endpoint.

    ``source`` is always "auto"; ``api_key`` is only sent when non-empty.
    Very long text is split into <= 4000 character chunks at paragraph
    boundaries and the translations are joined with newlines.
    """
    if not text or not text.strip():
        raise TranslateError("没有可翻译的文字")
    if not url or not url.strip():
        raise TranslateError("未配置翻译服务地址")
    url = url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise TranslateError("翻译服务地址需要以 http:// 或 https:// 开头")
    if not target or not target.strip():
        raise TranslateError("未指定翻译目标语言")

    chunks = _split_text(text)
    parts = [
        _request(chunk, target.strip(), url, api_key, timeout) for chunk in chunks
    ]
    return "\n".join(parts)


def _request(text: str, target: str, url: str, api_key: str, timeout: float) -> str:
    payload = {
        "q": text,
        "source": "auto",
        "target": target,
        "format": "text",
    }
    if api_key:
        payload["api_key"] = api_key

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise TranslateError(
                f"翻译服务拒绝访问（HTTP {exc.code}），请检查 API Key"
            ) from None
        if exc.code == 429:
            raise TranslateError("翻译请求过于频繁，请稍后再试") from None
        raise TranslateError(f"翻译服务返回错误（HTTP {exc.code}）") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise TranslateError("连接翻译服务超时，请检查网络或服务地址") from None
        raise TranslateError("无法连接翻译服务，请检查网络或服务地址") from None
    except (TimeoutError, socket.timeout):
        raise TranslateError("连接翻译服务超时，请检查网络或服务地址") from None
    except OSError:
        raise TranslateError("网络错误，无法连接翻译服务") from None

    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError:
        raise TranslateError("翻译服务返回了无法识别的数据") from None
    except json.JSONDecodeError:
        raise TranslateError("翻译服务返回的数据格式无效") from None

    translated = data.get("translatedText") if isinstance(data, dict) else None
    if not isinstance(translated, str):
        raise TranslateError("翻译服务返回的数据缺少译文")
    return translated


def _split_text(text: str) -> list[str]:
    """Split text into <= MAX_CHUNK chunks, keeping newlines between paragraphs."""
    if len(text) <= MAX_CHUNK:
        return [text]

    chunks: list[str] = []
    buf: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal buf, size
        if buf:
            chunks.append("\n".join(buf))
            buf = []
            size = 0

    for paragraph in text.split("\n"):
        while len(paragraph) > MAX_CHUNK:
            flush()
            chunks.append(paragraph[:MAX_CHUNK])
            paragraph = paragraph[MAX_CHUNK:]

        extra = len(paragraph) + (1 if buf else 0)
        if buf and size + extra > MAX_CHUNK:
            flush()
        if buf:
            size += 1
        buf.append(paragraph)
        size += len(paragraph)
    flush()
    return chunks
