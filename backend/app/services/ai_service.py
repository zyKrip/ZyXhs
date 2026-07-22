from __future__ import annotations

import json
import re
from typing import Any, Protocol

import requests

from backend.app.models import ModelConfig


DEFAULT_IMAGE_POLISH_PROMPT = "在保持原图主体、构图和文字内容不变的前提下，提升画面清晰度、色彩和光影质感，使整体更符合小红书精致风格"


def build_persona_prompt(persona) -> str:
    """Compose an AiPersona ORM object into a system-prompt prefix ('' when None)."""
    if persona is None:
        return ""
    parts = [f"你现在以小红书博主「{persona.name}」的身份进行创作。"]
    if (persona.bio or "").strip():
        parts.append(f"人设定位：{persona.bio.strip()}")
    if (persona.tone or "").strip():
        parts.append(f"语气风格：{persona.tone.strip()}")
    if (persona.audience or "").strip():
        parts.append(f"目标受众：{persona.audience.strip()}")
    if (persona.extra_instruction or "").strip():
        parts.append(f"创作要求：{persona.extra_instruction.strip()}")
    parts.append("所有输出必须符合这个博主的人设、语气和受众偏好。")
    return "\n".join(parts)


def _with_persona(system_prompt: str, persona: str) -> str:
    persona = (persona or "").strip()
    return f"{persona}\n\n{system_prompt}" if persona else system_prompt

_TITLE_MARKER_RE = re.compile(r"^\s*[#>\-*\s]*(?:\*\*)?标题(?:\*\*)?\s*[:：]\s*(.*)$")
_BODY_MARKER_RE = re.compile(r"(?:^|\n)\s*[#>\-*\s]*(?:\*\*)?正文(?:\*\*)?\s*[:：]\s*(?:\*\*)?\s*\n?")

_TITLE_WRAPPERS = "\"'“”‘’《》【】[]（）()*# "


def _clean_extracted_title(title: str) -> str:
    return title.strip().strip(_TITLE_WRAPPERS).strip()


def extract_title_and_body(content: str) -> tuple[str, str]:
    """Split AI output that may contain 标题：/正文： markers into (title, body).

    Models often mirror the prompt format and answer with
    "标题：xxx\n\n正文：\nyyy" even when asked not to. Returns ("", content)
    unchanged when no markers are found. The 正文 marker is only honored when
    everything before it looks like a title block, so a legitimate "正文："
    deep inside the body is kept.
    """
    text = (content or "").strip()
    if not text:
        return "", text

    body_match = _BODY_MARKER_RE.search(text)
    if body_match:
        head = text[: body_match.start()]
        head_lines = [line for line in head.splitlines() if line.strip()]
        title = ""
        for line in head_lines:
            title_match = _TITLE_MARKER_RE.match(line)
            if title_match:
                title = _clean_extracted_title(title_match.group(1))
                break
        head_is_title_block = bool(title) or (len(head_lines) <= 2 and len(head) <= 80)
        if not title and head_lines and head_is_title_block:
            title = _clean_extracted_title(head_lines[0])
        body = text[body_match.end():].strip()
        if body and head_is_title_block:
            return title, body

    lines = text.splitlines()
    title_match = _TITLE_MARKER_RE.match(lines[0])
    if title_match:
        body = "\n".join(lines[1:]).strip()
        if body:
            return _clean_extracted_title(title_match.group(1)), body

    return "", text


def clean_title_text(text: str) -> str:
    """Normalize a model-generated title: drop 标题： markers, quotes and brackets."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines:
        return ""
    line = lines[0]
    title_match = _TITLE_MARKER_RE.match(line)
    if title_match:
        candidate = _clean_extracted_title(title_match.group(1))
        if not candidate and len(lines) > 1:
            candidate = _clean_extracted_title(lines[1])
        return candidate
    return _clean_extracted_title(line)


class TextAiClient(Protocol):
    def rewrite_note(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        title: str,
        body: str,
        instruction: str,
        persona: str = "",
    ) -> str:
        ...

    def generate_note(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        topic: str,
        reference: str,
        instruction: str,
        persona: str = "",
    ) -> dict[str, str]:
        ...

    def generate_titles(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        title: str,
        body: str,
        count: int,
        persona: str = "",
    ) -> list[str]:
        ...

    def generate_tags(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        title: str,
        body: str,
        count: int,
        persona: str = "",
    ) -> list[str]:
        ...

    def polish_text(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        text: str,
        instruction: str,
        persona: str = "",
    ) -> str:
        ...


class ImageAiClient(Protocol):
    def generate_cover(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        prompt: str,
        size: str,
        style: str,
    ) -> dict[str, Any]:
        ...

    def generate_image(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        prompt: str,
        reference_images: list[str] | None = None,
    ) -> dict[str, Any]:
        ...

    def describe_image(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        image_url: str,
        instruction: str,
    ) -> str:
        ...


def polish_image_urls(
    *,
    image_client: ImageAiClient,
    model_config: ModelConfig,
    api_key: str,
    urls: list[str],
    prompt: str = "",
) -> tuple[list[str], int]:
    """Polish each image URL with the image model, keeping the original on failure.

    Returns the URL list (same order/length) and how many were actually replaced.
    """
    effective_prompt = (prompt or "").strip() or DEFAULT_IMAGE_POLISH_PROMPT
    polished: list[str] = []
    replaced = 0
    for url in urls:
        if not url:
            polished.append(url)
            continue
        try:
            result = image_client.generate_image(
                model_config=model_config,
                api_key=api_key,
                prompt=effective_prompt,
                reference_images=[url],
            )
            new_url = result.get("url") or ""
        except Exception:
            new_url = ""
        # b64_json payloads cannot be uploaded to XHS by URL, so treat them as a failure too
        if new_url.startswith("http://") or new_url.startswith("https://"):
            polished.append(new_url)
            replaced += 1
        else:
            polished.append(url)
    return polished, replaced


def _candidate_response_encodings(response: requests.Response) -> list[str]:
    encodings: list[str] = []
    for encoding in ("utf-8-sig", "utf-8", response.apparent_encoding, response.encoding):
        normalized = (encoding or "").strip()
        if normalized and normalized.lower() not in {item.lower() for item in encodings}:
            encodings.append(normalized)
    return encodings


def _load_json_response(response: requests.Response) -> Any:
    raw = response.content
    last_error: Exception | None = None
    for encoding in _candidate_response_encodings(response):
        try:
            return json.loads(raw.decode(encoding))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            last_error = exc

    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        last_error = exc

    raise ValueError("AI response is not valid JSON") from last_error


class OpenAICompatibleTextClient:
    def _complete(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
    ) -> str:
        if not model_config.base_url:
            raise ValueError("Text model base_url is required")
        if not model_config.model_name:
            raise ValueError("Text model_name is required")
        if not api_key:
            raise ValueError("Text model api_key is required")

        endpoint = f"{model_config.base_url.rstrip('/')}/chat/completions"
        response = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model_config.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
            },
            timeout=60,
        )
        response.raise_for_status()
        payload = _load_json_response(response)
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("AI response missing choices[0].message.content") from exc
        if not isinstance(content, str) or not content.strip():
            raise ValueError("AI response content is empty")
        return content.strip()

    def rewrite_note(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        title: str,
        body: str,
        instruction: str,
        persona: str = "",
    ) -> str:
        content = self._complete(
            model_config=model_config,
            api_key=api_key,
            system_prompt=_with_persona(
                "你是小红书内容运营编辑，负责在保留事实的前提下改写成自然、可发布的种草笔记。"
                "只输出改写后的正文文本，不要输出标题，也不要输出「标题：」「正文：」等任何标记或额外说明。",
                persona,
            ),
            user_prompt=(
                f"改写要求：{instruction or '提升表达、增强小红书语感'}\n\n"
                f"参考标题：{title}\n\n原正文：\n{body}"
            ),
        )
        # Defensive: some models still mirror the 标题：/正文： layout
        _, rewritten_body = extract_title_and_body(content)
        return rewritten_body or content

    def generate_note(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        topic: str,
        reference: str,
        instruction: str,
        persona: str = "",
    ) -> dict[str, str]:
        content = self._complete(
            model_config=model_config,
            api_key=api_key,
            system_prompt=_with_persona("你是小红书内容策划，输出可发布的标题和正文。", persona),
            user_prompt=(
                "请生成一篇小红书笔记，格式必须是：\n标题：...\n正文：...\n\n"
                f"选题：{topic}\n参考材料：{reference or '无'}\n要求：{instruction or '自然、有信息密度'}"
            ),
        )
        extracted_title, body = extract_title_and_body(content)
        return {"title": extracted_title or topic, "body": body}

    def generate_titles(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        title: str,
        body: str,
        count: int,
        persona: str = "",
    ) -> list[str]:
        content = self._complete(
            model_config=model_config,
            api_key=api_key,
            system_prompt=_with_persona("你是小红书标题优化专家。只输出标题本身，每行一个，不要编号或「标题：」等前缀。", persona),
            user_prompt=f"请给出 {count} 个小红书标题，每行一个。\n原标题：{title}\n正文：{body}",
        )
        items = []
        for line in content.splitlines():
            cleaned = clean_title_text(line.strip(" -0123456789.、"))
            if cleaned:
                items.append(cleaned)
        return items[:count]

    def generate_tags(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        title: str,
        body: str,
        count: int,
        persona: str = "",
    ) -> list[str]:
        content = self._complete(
            model_config=model_config,
            api_key=api_key,
            system_prompt=_with_persona("你是小红书 SEO 和话题标签专家。", persona),
            user_prompt=f"请给出 {count} 个小红书话题标签，只输出标签，用逗号或换行分隔。\n标题：{title}\n正文：{body}",
        )
        separators = content.replace("，", ",").replace("\n", ",").split(",")
        return [item.strip().lstrip("#") for item in separators if item.strip()][:count]

    def polish_text(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        text: str,
        instruction: str,
        persona: str = "",
    ) -> str:
        content = self._complete(
            model_config=model_config,
            api_key=api_key,
            system_prompt=_with_persona("你是小红书正文润色编辑。只输出润色后的文本，不要输出「标题：」「正文：」等任何标记或额外说明。", persona),
            user_prompt=f"润色要求：{instruction or '更自然、清晰、有种草感'}\n\n原文：\n{text}",
        )
        _, polished = extract_title_and_body(content)
        return polished or content


class OpenAICompatibleImageClient:
    def _validate(self, *, model_config: ModelConfig, api_key: str) -> None:
        if not model_config.base_url:
            raise ValueError("Image model base_url is required")
        if not model_config.model_name:
            raise ValueError("Image model_name is required")
        if not api_key:
            raise ValueError("Image model api_key is required")

    def generate_cover(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        prompt: str,
        size: str,
        style: str,
    ) -> dict[str, Any]:
        return self.generate_image(
            model_config=model_config, api_key=api_key, prompt=f"{prompt}\nStyle: {style or 'clean XHS cover'}",
        )

    def generate_image(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        prompt: str,
        reference_images: list[str] | None = None,
    ) -> dict[str, Any]:
        self._validate(model_config=model_config, api_key=api_key)
        endpoint = f"{model_config.base_url.rstrip('/')}/images/generations"
        body: dict[str, Any] = {
            "model": model_config.model_name,
            "prompt": prompt,
            "response_format": "url",
        }
        if reference_images:
            resolved = [self._resolve_image_ref(url) for url in reference_images]
            if len(resolved) == 1:
                body["image"] = resolved[0]
            else:
                body["image"] = resolved
                body["sequential_image_generation"] = "disabled"
            body["watermark"] = False
        try:
            response = requests.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=body,
                timeout=180,
            )
            response.raise_for_status()
        except requests.HTTPError as exc:
            detail = ""
            try:
                error_payload = _load_json_response(exc.response) if exc.response else {}
                detail = error_payload.get("error", {}).get("message", "") if isinstance(error_payload, dict) else ""
            except Exception:
                pass
            raise ValueError(f"图片生成失败: {detail or exc}") from exc
        payload = _load_json_response(response)
        try:
            item = payload["data"][0]
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("Image response missing data[0]") from exc
        image_ref = item.get("url") or item.get("b64_json")
        if not isinstance(image_ref, str) or not image_ref:
            raise ValueError("Image response missing url or b64_json")
        return {"url": image_ref, "raw": payload}

    @staticmethod
    def _resolve_image_ref(url: str) -> str:
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if url.startswith("/api/files/media/"):
            import base64
            from pathlib import Path
            from backend.app.core.config import get_settings
            file_name = url.split("/")[-1]
            local = Path(get_settings().storage_dir) / "media" / file_name
            if local.is_file():
                raw = local.read_bytes()
                ext = local.suffix.lower().lstrip(".")
                mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp"}.get(ext, "image/png")
                return f"data:{mime};base64,{base64.b64encode(raw).decode()}"
        return url

    def describe_image(
        self,
        *,
        model_config: ModelConfig,
        api_key: str,
        image_url: str,
        instruction: str,
    ) -> str:
        self._validate(model_config=model_config, api_key=api_key)
        endpoint = f"{model_config.base_url.rstrip('/')}/chat/completions"
        response = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model_config.model_name,
                "messages": [
                    {"role": "system", "content": "你是小红书图片分析助手。"},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": instruction or "描述这张图片适合的小红书卖点。"},
                            {"type": "image_url", "image_url": {"url": image_url}},
                        ],
                    },
                ],
            },
            timeout=120,
        )
        response.raise_for_status()
        payload = _load_json_response(response)
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("AI response missing choices[0].message.content") from exc
        if not isinstance(content, str) or not content.strip():
            raise ValueError("AI image description is empty")
        return content.strip()
