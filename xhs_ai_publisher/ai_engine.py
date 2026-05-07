"""AI内容分析与生成模块"""

import base64
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import AIConfig, ContentGenConfig
from .scraper import XhsNote


@dataclass
class ContentAnalysis:
    """内容分析结果"""
    topic: str = ""
    theme: str = ""
    target_audience: str = ""
    key_points: list[str] = field(default_factory=list)
    emotion_tone: str = ""
    trending_elements: list[str] = field(default_factory=list)
    summary: str = ""
    score: float = 0.0  # 内容质量评分 0-10


@dataclass
class GeneratedPost:
    """AI生成的帖子"""
    title: str = ""
    content: str = ""
    tags: list[str] = field(default_factory=list)
    cover_prompt: str = ""  # 封面图生成提示词
    image_prompts: list[str] = field(default_factory=list)  # 配图生成提示词
    analysis: Optional[ContentAnalysis] = None
    source_notes: list[str] = field(default_factory=list)  # 参考来源笔记ID


class AIAnalyzer:
    """AI内容分析器"""

    def __init__(self, config: AIConfig):
        self.config = config
        self._client = None

    def _get_client(self):
        """获取OpenAI兼容客户端"""
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
            )
        return self._client

    def _chat(self, system: str, user: str, temperature: Optional[float] = None) -> str:
        """发送聊天请求"""
        client = self._get_client()
        resp = client.chat.completions.create(
            model=self.config.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature or self.config.temperature,
            max_tokens=self.config.max_tokens,
        )
        return resp.choices[0].message.content or ""

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    def analyze_note(self, note: XhsNote) -> ContentAnalysis:
        """分析单条笔记内容"""
        system = """你是一位资深的小红书内容分析师。请分析以下小红书笔记，给出结构化的分析结果。
返回JSON格式（不要包含markdown代码块）：
{
    "topic": "主题分类",
    "theme": "核心主题",
    "target_audience": "目标受众画像",
    "key_points": ["核心要点1", "核心要点2", ...],
    "emotion_tone": "情感基调",
    "trending_elements": ["流行元素1", "流行元素2", ...],
    "summary": "一句话总结",
    "score": 8.5
}"""

        user = f"""标题: {note.title}
内容: {note.content}
作者: {note.author}
标签: {', '.join(note.tags)}
点赞: {note.likes}, 收藏: {note.collects}, 评论: {note.comments}"""

        result_str = self._chat(system, user)
        try:
            import json
            # 清理可能存在的markdown代码块标记
            result_str = result_str.strip()
            if result_str.startswith("```"):
                result_str = result_str.split("\n", 1)[1] if "\n" in result_str else result_str[3:]
            if result_str.endswith("```"):
                result_str = result_str[:-3]
            result_str = result_str.strip()

            data = json.loads(result_str)
            return ContentAnalysis(**data)
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(f"解析分析结果失败: {e}, 原始结果: {result_str[:200]}")
            return ContentAnalysis(summary=result_str[:200])

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    def analyze_trending(self, notes: list[XhsNote]) -> dict:
        """分析一组笔记的趋势和热门话题"""
        system = """你是一位小红书内容趋势分析师。分析以下多篇小红书笔记，找出热门趋势。

返回JSON格式（不要包含markdown代码块）：
{
    "hot_topics": [{"topic": "话题", "heat": 85, "description": "描述"}],
    "content_patterns": ["内容模式1", "内容模式2"],
    "audience_insights": "受众洞察总结",
    "recommended_angles": ["推荐创作角度1", "推荐创作角度2", "推荐创作角度3"],
    "hashtag_suggestions": ["推荐话题标签1", "推荐话题标签2"]
}"""

        notes_text = ""
        for i, note in enumerate(notes[:30], 1):
            notes_text += f"\n---\n[{i}] {note.title}\n{note.content[:300]}\n标签: {', '.join(note.tags)} 互动:{note.engagement_score:.0f}"

        result_str = self._chat(system, f"分析以下笔记趋势：\n{notes_text}", temperature=0.5)
        try:
            import json
            result_str = result_str.strip()
            if result_str.startswith("```"):
                result_str = result_str.split("\n", 1)[1] if "\n" in result_str else result_str[3:]
            if result_str.endswith("```"):
                result_str = result_str[:-3]
            return json.loads(result_str.strip())
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(f"解析趋势分析失败: {e}")
            return {"hot_topics": [], "audience_insights": result_str[:300]}

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    def analyze_trending_from_keywords(self, keywords: list[str]) -> dict:
        """根据关键词直接生成趋势分析（无需抓取数据）"""
        system = """你是一位小红书爆款内容策划专家。根据给定的创作关键词，生成有参考价值的趋势分析。

返回JSON格式（不要包含markdown代码块）：
{
    "hot_topics": [{"topic": "话题", "heat": 85, "description": "该话题下什么内容容易火"}],
    "content_patterns": ["小红书爆款标题公式", "高互动内容结构"],
    "audience_insights": "该领域用户偏好总结",
    "recommended_angles": ["具体创作角度1（含标题示例）", "具体创作角度2（含标题示例）", "具体创作角度3（含标题示例）", "具体创作角度4", "具体创作角度5", "具体创作角度6", "具体创作角度7", "具体创作角度8", "具体创作角度9", "具体创作角度10"],
    "hashtag_suggestions": ["推荐话题标签1", "推荐话题标签2"]
}"""
        kw_list = ", ".join(keywords)
        result_str = self._chat(system, f"基于以下关键词生成小红书趋势分析：{kw_list}", temperature=0.7)
        try:
            import json
            result_str = result_str.strip()
            if result_str.startswith("```"):
                result_str = result_str.split("\n", 1)[1] if "\n" in result_str else result_str[3:]
            if result_str.endswith("```"):
                result_str = result_str[:-3]
            data = json.loads(result_str.strip())
            logger.info(f"AI趋势生成成功: {len(data.get('recommended_angles', []))} 个创作角度")
            return data
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(f"解析AI趋势失败: {e}")
            # 用关键词生成足够的创作角度
            angles = [f"创作关于{kw}的小红书爆款笔记" for kw in keywords]
            while len(angles) < 10:
                angles.extend(angles[:3])
            return {
                "hot_topics": [{"topic": kw, "heat": 80, "description": f"关于{kw}的热门内容"} for kw in keywords],
                "recommended_angles": angles[:10],
                "hashtag_suggestions": [f"#{kw}" for kw in keywords],
            }


class ContentGenerator:
    """AI内容生成器"""

    def __init__(self, ai_config: AIConfig, gen_config: ContentGenConfig):
        self.ai_config = ai_config
        self.gen_config = gen_config
        self._client = None

    def _get_client(self):
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=self.ai_config.api_key,
                base_url=self.ai_config.base_url,
            )
        return self._client

    def _chat(self, system: str, user: str, temperature: Optional[float] = None) -> str:
        client = self._get_client()
        resp = client.chat.completions.create(
            model=self.ai_config.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature or self.ai_config.temperature,
            max_tokens=self.ai_config.max_tokens,
        )
        return resp.choices[0].message.content or ""

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    def generate_post(
        self,
        topic: str,
        angle: str = "",
        reference_notes: Optional[list[XhsNote]] = None,
        style: Optional[str] = None,
    ) -> GeneratedPost:
        """
        根据主题和参考笔记生成新的帖子

        Args:
            topic: 帖子主题
            angle: 创作角度
            reference_notes: 参考笔记列表
            style: 内容风格
        """
        style = style or self.gen_config.style

        system = f"""你是一位小红书顶级内容创作者，擅长"{style}"写作风格。
你的内容特点：
- 标题吸引眼球，善用emoji
- 内容有干货、有情感共鸣
- 善用分段和emoji增加可读性
- 结尾有互动引导

请生成一篇全新的小红书图文帖，要求原创性高，不要直接复制参考内容。
返回JSON格式（不要包含markdown代码块）：
{{
    "title": "标题（15-25字，吸引眼球）",
    "content": "正文内容（300-800字）",
    "tags": ["标签1", "标签2", "标签3", ...],
    "cover_prompt": "封面图英文提示词（用于AI生图，详细描述画面）",
    "image_prompts": ["配图1英文提示词", "配图2英文提示词"]
}}"""

        user_parts = [f"创作主题: {topic}"]
        if angle:
            user_parts.append(f"创作角度: {angle}")

        if reference_notes:
            refs = "\n".join([
                f"- {n.title}: {n.content[:200]}..." for n in reference_notes[:5]
            ])
            user_parts.append(f"参考笔记（仅供风格和灵感参考，请创作原创内容）:\n{refs}")

        user_parts.append(f"图片风格: {self.gen_config.image_style}")

        result_str = self._chat(system, "\n\n".join(user_parts), temperature=0.8)
        try:
            import json
            result_str = result_str.strip()
            if result_str.startswith("```"):
                result_str = result_str.split("\n", 1)[1] if "\n" in result_str else result_str[3:]
            if result_str.endswith("```"):
                result_str = result_str[:-3]
            data = json.loads(result_str.strip())
            return GeneratedPost(
                title=data.get("title", ""),
                content=data.get("content", ""),
                tags=data.get("tags", []),
                cover_prompt=data.get("cover_prompt", ""),
                image_prompts=data.get("image_prompts", []),
                source_notes=[n.note_id for n in (reference_notes or [])],
            )
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(f"解析生成结果失败: {e}")
            return GeneratedPost(title=topic, content=result_str)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    def generate_image(self, prompt: str, size: str = "1024x1024") -> Optional[bytes]:
        """
        生成图片
        支持：OpenAI兼容API / 硅基流动(SiliconFlow) / 魔塔社区(ModelScope) / TTAPI(Gemini)

        Args:
            prompt: 图片描述提示词
            size: 图片尺寸
        Returns:
            图片二进制数据
        """
        model = self.gen_config.image_model
        if not model or model.lower() in ("", "none"):
            return None

        import httpx
        img_base_url = self.gen_config.image_base_url or self.ai_config.base_url
        img_api_key = self.gen_config.image_api_key or self.ai_config.api_key

        # 按 prompt 生成固定种子，同一篇内容的配图风格更一致
        seed = hash(prompt) % (2**32 - 1)

        # TTAPI (Gemini)
        if "ttapi" in img_base_url.lower():
            return self._generate_image_ttapi(prompt, model, img_api_key)

        # 魔塔社区(ModelScope)
        if "modelscope" in img_base_url.lower():
            return self._generate_image_modelscope(prompt, model, img_base_url, img_api_key)

        # 硅基流动(SiliconFlow) - 直接HTTP调用，支持更多参数
        if "siliconflow" in img_base_url.lower():
            return self._generate_image_siliconflow(prompt, model, img_base_url, img_api_key, seed)

        # OpenAI 兼容模式（通用）
        from openai import OpenAI
        img_client = OpenAI(api_key=img_api_key, base_url=img_base_url)
        try:
            response = img_client.images.generate(model=model, prompt=prompt, size=size, n=1)
            image_url = response.data[0].url
            if image_url:
                img_resp = httpx.get(image_url, timeout=60)
                return img_resp.content
        except Exception as e:
            logger.error(f"生成图片失败: {e}")
        return None

    def _generate_image_siliconflow(self, prompt: str, model: str, base_url: str, api_key: str, seed: int) -> Optional[bytes]:
        """使用硅基流动 SiliconFlow API 生成图片"""
        import httpx
        import json
        url = f"{base_url.rstrip('/')}/images/generations"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "prompt": prompt,
            "image_size": "1024x1024",
            "batch_size": 1,
            "num_inference_steps": 20,
            "guidance_scale": 7.5,
            "seed": seed,
        }
        try:
            resp = httpx.post(url, json=payload, headers=headers, timeout=120)
            resp.raise_for_status()
            data = resp.json()
            # OpenAI 兼容格式
            img_url = data.get("data", [{}])[0].get("url", "")
            if not img_url:
                img_url = data.get("data", [{}])[0].get("b64_json", "")
            if img_url and img_url.startswith("http"):
                img_resp = httpx.get(img_url, timeout=60)
                return img_resp.content
            elif img_url:
                import base64
                return base64.b64decode(img_url)
            logger.warning(f"SiliconFlow 返回无图片: {json.dumps(data, ensure_ascii=False)[:300]}")
        except Exception as e:
            logger.error(f"SiliconFlow 图片生成失败: {e}")
        return None

    def _generate_image_ttapi(self, prompt: str, model: str, api_key: str) -> Optional[bytes]:
        """使用 TTAPI (Gemini) 生成图片"""
        import httpx
        import json
        url = "https://api.ttapi.org/gemini/image/generate"
        headers = {
            "TT-API-KEY": api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "prompt": prompt,
            "model": model,
            "aspect_ratio": "1:1",
            "image_size": "1K",
            "sync_return": "true",
        }
        try:
            resp = httpx.post(url, json=payload, headers=headers, timeout=120)
            resp.raise_for_status()
            data = resp.json()

            # 调试：打印完整响应结构
            logger.debug(f"TTAPI 响应: {json.dumps(data, ensure_ascii=False)[:1000]}")

            # 探索所有可能的路径
            d = data.get("data", data)
            if isinstance(d, dict):
                # 检查各种可能的 image 字段
                for key in ("url", "image_url", "images", "image", "result", "output", "base64"):
                    val = d.get(key)
                    if isinstance(val, str) and val.startswith("http"):
                        img_resp = httpx.get(val, timeout=60)
                        return img_resp.content
                    elif isinstance(val, str) and len(val) > 100:
                        # 可能是 base64
                        import base64
                        try:
                            return base64.b64decode(val)
                        except Exception:
                            pass
                    elif isinstance(val, list) and val:
                        first = val[0]
                        if isinstance(first, str) and first.startswith("http"):
                            img_resp = httpx.get(first, timeout=60)
                            return img_resp.content

            logger.warning(f"TTAPI 返回无图片: {str(data)[:500]}")
        except Exception as e:
            logger.error(f"TTAPI 图片生成失败: {e}")
        return None

    def _generate_image_modelscope(self, prompt: str, model: str, base_url: str, api_key: str) -> Optional[bytes]:
        """使用魔塔社区 ModelScope API 生成图片（异步任务模式）"""
        import httpx
        import json
        import time

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-ModelScope-Async-Mode": "true",
        }

        def _fmt_quota(resp: httpx.Response) -> str:
            """从响应头中提取额度信息"""
            parts = []
            for key, label in [
                ("modelscope-ratelimit-requests-remaining", "用户剩余"),
                ("modelscope-ratelimit-requests-limit", "用户总限额"),
                ("modelscope-ratelimit-model-requests-remaining", "模型剩余"),
                ("modelscope-ratelimit-model-requests-limit", "模型总限额"),
            ]:
                val = resp.headers.get(key)
                if val is not None:
                    parts.append(f"{label}={val}")
            return " | ".join(parts) if parts else ""

        # 1. 提交任务（带指数退避重试，处理 429 限流）
        max_retries = 5
        base_delay = 10  # 初始等待 10s
        task_id = None
        for attempt in range(max_retries):
            try:
                payload = {"model": model, "prompt": prompt}
                resp = httpx.post(
                    f"{base_url.rstrip('/')}/v1/images/generations",
                    headers=headers,
                    json=payload,
                    timeout=30,
                )
                quota = _fmt_quota(resp)
                if quota:
                    logger.info(f"ModelScope 额度: {quota}")
                else:
                    # 调试：实际后端返回了哪些 modelscope 相关头
                    scope_headers = {
                        k: v for k, v in resp.headers.items()
                        if "modelscope" in k.lower()
                    }
                    if scope_headers:
                        logger.debug(f"ModelScope 原始限流头: {scope_headers}")
                    else:
                        logger.debug("ModelScope 未返回任何限流头信息（可能图片接口不支持）")
                if resp.status_code == 429:
                    if attempt < max_retries - 1:
                        delay = base_delay * (2 ** attempt)
                        log_extra = f" | {quota}" if quota else ""
                        logger.warning(
                            f"ModelScope 429 限流，{delay:.0f}s 后重试 "
                            f"({attempt + 1}/{max_retries}){log_extra}"
                        )
                        time.sleep(delay)
                        continue
                    else:
                        log_extra = f" | {quota}" if quota else ""
                        logger.error(
                            f"ModelScope 429 限流，已达最大重试次数 "
                            f"{max_retries}{log_extra}"
                        )
                        return None
                resp.raise_for_status()
                task_id = resp.json().get("task_id")
                if not task_id:
                    logger.error("ModelScope 未返回 task_id")
                    return None
                break  # 成功提交
            except (httpx.HTTPStatusError, httpx.RequestError) as e:
                if attempt < max_retries - 1:
                    delay = base_delay * (2 ** attempt)
                    logger.warning(
                        f"ModelScope 提交失败: {e}，{delay:.0f}s 后重试 "
                        f"({attempt + 1}/{max_retries})..."
                    )
                    time.sleep(delay)
                else:
                    logger.error(
                        f"ModelScope 提交任务失败（已重试 {max_retries} 次）: {e}"
                    )
                    return None

        # 2. 轮询结果
        poll_headers = {
            "Authorization": f"Bearer {api_key}",
            "X-ModelScope-Task-Type": "image_generation",
        }

        max_attempts = 60
        for attempt in range(max_attempts):
            try:
                result = httpx.get(
                    f"{base_url.rstrip('/')}/v1/tasks/{task_id}",
                    headers=poll_headers,
                    timeout=30,
                )
                result.raise_for_status()
                data = result.json()
                status = data.get("task_status", "")

                if status == "SUCCEED":
                    output_images = data.get("output_images", [])
                    if output_images:
                        img_resp = httpx.get(output_images[0], timeout=60)
                        return img_resp.content
                    logger.warning(f"ModelScope 成功但无图片: {data}")
                    return None
                elif status == "FAILED":
                    logger.error(f"ModelScope 生成失败: {data}")
                    return None
                # 还在处理中，继续等待
                time.sleep(3)
            except Exception as e:
                logger.error(f"ModelScope 轮询失败: {e}")
                return None

        logger.error("ModelScope 轮询超时")
        return None

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    def refine_content(self, post: GeneratedPost, feedback: str) -> GeneratedPost:
        """根据反馈优化已生成的内容"""
        system = """你是一位小红书内容优化专家。根据用户反馈优化帖子内容。
返回JSON格式（不要包含markdown代码块）：
{
    "title": "优化后的标题",
    "content": "优化后的正文",
    "tags": ["标签1", "标签2"]
}"""

        user = f"""原标题: {post.title}
原内容: {post.content}
原标签: {', '.join(post.tags)}

优化反馈: {feedback}"""

        result_str = self._chat(system, user)
        try:
            import json
            result_str = result_str.strip()
            if result_str.startswith("```"):
                result_str = result_str.split("\n", 1)[1] if "\n" in result_str else result_str[3:]
            if result_str.endswith("```"):
                result_str = result_str[:-3]
            data = json.loads(result_str.strip())
            post.title = data.get("title", post.title)
            post.content = data.get("content", post.content)
            post.tags = data.get("tags", post.tags)
        except (json.JSONDecodeError, TypeError):
            logger.warning("优化结果解析失败，保持原内容")
        return post
