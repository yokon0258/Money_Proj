"""图文帖子创建与发布模块"""

import asyncio
import base64
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger

from .ai_engine import GeneratedPost
from .config import XhsConfig, PublisherConfig


@dataclass
class PublishResult:
    """发布结果"""
    success: bool = False
    post_id: str = ""
    url: str = ""
    message: str = ""
    timestamp: str = ""


@dataclass
class DraftPost:
    """草稿帖"""
    post: GeneratedPost
    images: list[str] = field(default_factory=list)  # 本地图片路径
    status: str = "draft"  # draft / ready / published / failed
    publish_result: Optional[PublishResult] = None
    created_at: str = ""
    published_at: str = ""


class PostPublisher:
    """小红书帖子发布器"""

    def __init__(self, xhs_config: XhsConfig, pub_config: PublisherConfig):
        self.xhs_config = xhs_config
        self.pub_config = pub_config
        self._browser = None
        self._context = None
        self._page = None
        self._playwright = None
        self.output_dir = Path("output")
        self.output_dir.mkdir(exist_ok=True)

    async def _ensure_browser(self):
        """确保浏览器已启动"""
        if self._page is not None:
            return

        try:
            from playwright.async_api import async_playwright
        except ImportError:
            raise ImportError("请安装playwright: pip install playwright && playwright install chromium")

        pw = await async_playwright().start()
        launch_args = [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
        ]

        self._browser = await pw.chromium.launch(
            headless=False,  # 发布操作建议非无头模式，便于调试和验证
            args=launch_args,
        )
        self._context = await self._browser.new_context(
            user_agent=self.xhs_config.user_agent,
            viewport={"width": 1920, "height": 1080},
        )

        # 注入Cookie
        if self.xhs_config.cookie:
            cookies = self._parse_cookies(self.xhs_config.cookie)
            await self._context.add_cookies(cookies)

        self._page = await self._context.new_page()
        self._playwright = pw

    def _parse_cookies(self, cookie_str: str) -> list[dict]:
        """解析cookie字符串"""
        cookies = []
        for item in cookie_str.split(";"):
            item = item.strip()
            if "=" in item:
                name, value = item.split("=", 1)
                cookies.append({
                    "name": name.strip(),
                    "value": value.strip(),
                    "domain": ".xiaohongshu.com",
                    "path": "/",
                })
        return cookies

    def save_draft(self, post: GeneratedPost, images: Optional[list[str]] = None) -> DraftPost:
        """
        保存帖子为草稿

        Args:
            post: 生成的帖子内容
            images: 图片路径列表
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        draft_dir = self.output_dir / f"draft_{timestamp}"
        draft_dir.mkdir(parents=True, exist_ok=True)

        # 保存帖子内容
        content_data = {
            "title": post.title,
            "content": post.content,
            "tags": post.tags,
            "cover_prompt": post.cover_prompt,
            "image_prompts": post.image_prompts,
            "source_notes": post.source_notes,
        }
        with open(draft_dir / "content.json", "w", encoding="utf-8") as f:
            json.dump(content_data, f, ensure_ascii=False, indent=2)

        # 复制图片
        saved_images = []
        if images:
            import shutil
            for i, img_path in enumerate(images):
                src = Path(img_path)
                if src.exists():
                    dst = draft_dir / f"image_{i + 1}{src.suffix}"
                    shutil.copy2(src, dst)
                    saved_images.append(str(dst))
                else:
                    logger.warning(f"图片不存在: {img_path}")

        draft = DraftPost(
            post=post,
            images=saved_images,
            status="ready" if saved_images else "draft",
            created_at=datetime.now().isoformat(),
        )

        logger.info(f"草稿已保存: {draft_dir}")
        return draft

    async def publish_post(self, post: GeneratedPost, images: list[str]) -> PublishResult:
        """
        发布帖子到小红书

        Args:
            post: 帖子内容
            images: 要上传的图片路径列表
        """
        await self._ensure_browser()

        # 检查图片
        valid_images = [p for p in images if Path(p).exists()]
        if not valid_images:
            return PublishResult(success=False, message="没有可用的图片")

        try:
            # 进入创作页面
            creator_url = f"{self.xhs_config.base_url}/creator/publish"
            logger.info(f"进入创作页面: {creator_url}")
            await self._page.goto(creator_url, wait_until="networkidle", timeout=30000)
            await asyncio.sleep(3)

            # 上传图片
            logger.info(f"正在上传 {len(valid_images)} 张图片...")
            upload_input = await self._page.query_selector('input[type="file"]')
            if upload_input:
                await upload_input.set_input_files(valid_images)
                await asyncio.sleep(5)  # 等待图片上传和预览
                logger.info("图片上传完成")
            else:
                logger.warning("未找到上传输入框，尝试拖拽上传")
                # 备用方案：使用拖拽上传
                for img in valid_images:
                    await self._page.evaluate(
                        """(src) => {
                            const dt = new DataTransfer();
                            // 简化的拖拽逻辑
                            const dropZone = document.querySelector('[class*="upload"]');
                            if (dropZone) {
                                const event = new DragEvent('drop', { dataTransfer: dt });
                                dropZone.dispatchEvent(event);
                            }
                        }""",
                        img,
                    )
                await asyncio.sleep(5)

            # 填写标题
            logger.info("填写标题...")
            title_editor = await self._page.wait_for_selector(
                '#post-textarea', timeout=10000
            )
            if title_editor:
                # 小红书的编辑器通常将标题和正文分开
                # 先填标题
                await title_editor.click()
                await self._page.keyboard.type(post.title, delay=50)
                await asyncio.sleep(0.5)
                # 换行后填正文
                await self._page.keyboard.press("Enter")
                await self._page.keyboard.type(post.content, delay=30)
                logger.info("标题和正文填写完成")

            # 添加话题标签
            if post.tags:
                logger.info(f"添加话题标签: {', '.join(post.tags)}")
                for tag in post.tags[:5]:  # 最多5个标签
                    try:
                        tag_input = await self._page.query_selector(
                            '[placeholder*="话题"], [placeholder*="标签"]'
                        )
                        if tag_input:
                            await tag_input.click()
                            await self._page.keyboard.type(f"#{tag}", delay=30)
                            await asyncio.sleep(1)
                            # 等待下拉建议出现并点击第一个
                            await self._page.keyboard.press("Enter")
                            await asyncio.sleep(0.5)
                    except Exception as e:
                        logger.debug(f"添加标签 {tag} 失败: {e}")

            await asyncio.sleep(2)

            # 发布前检查
            if not self.pub_config.auto_publish:
                logger.info("auto_publish=False，跳过实际发布。请在浏览器中手动确认发布。")
                # 保存当前页面截图
                screenshot_path = self.output_dir / "pre_publish_screenshot.png"
                await self._page.screenshot(path=str(screenshot_path))
                logger.info(f"预发布截图已保存: {screenshot_path}")
                return PublishResult(
                    success=False,
                    message="auto_publish关闭，请在浏览器中手动确认发布",
                    timestamp=datetime.now().isoformat(),
                )

            # 点击发布按钮
            logger.info("正在发布...")
            publish_btn = await self._page.query_selector(
                'button:has-text("发布"), [class*="publish"]'
            )
            if publish_btn:
                await publish_btn.click()
                await asyncio.sleep(5)

                # 检查是否发布成功
                current_url = self._page.url
                if "creator/publish" not in current_url:
                    return PublishResult(
                        success=True,
                        url=current_url,
                        message="发布成功",
                        timestamp=datetime.now().isoformat(),
                    )

            return PublishResult(
                success=False,
                message="未找到发布按钮或发布失败",
                timestamp=datetime.now().isoformat(),
            )

        except Exception as e:
            logger.error(f"发布过程中出错: {e}")
            # 保存错误截图
            try:
                screenshot_path = self.output_dir / "error_screenshot.png"
                await self._page.screenshot(path=str(screenshot_path))
            except Exception:
                pass
            return PublishResult(
                success=False,
                message=f"发布失败: {str(e)}",
                timestamp=datetime.now().isoformat(),
            )

    async def publish_draft(self, draft: DraftPost) -> PublishResult:
        """发布草稿"""
        if not draft.images:
            logger.warning("草稿没有图片，无法发布")
            return PublishResult(success=False, message="草稿没有图片")

        result = await self.publish_post(draft.post, draft.images)
        draft.status = "published" if result.success else "failed"
        draft.publish_result = result
        draft.published_at = datetime.now().isoformat() if result.success else ""
        return result

    async def close(self):
        """关闭浏览器"""
        if self._playwright:
            await self._playwright.stop()
            self._page = None
            self._context = None
            self._browser = None
