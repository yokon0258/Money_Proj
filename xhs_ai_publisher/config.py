"""配置加载模块"""

import yaml
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class XhsConfig:
    cookie: str = ""
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    )
    base_url: str = "https://www.xiaohongshu.com"


@dataclass
class AIConfig:
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o"
    temperature: float = 0.7
    max_tokens: int = 4096


@dataclass
class ScraperConfig:
    keywords: list[str] = field(default_factory=lambda: ["美食探店"])


@dataclass
class ContentGenConfig:
    style: str = "种草风"
    daily_post_limit: int = 10
    image_style: str = "clean, bright, lifestyle photography"
    image_model: str = "dall-e-3"
    image_api_key: str = ""
    image_base_url: str = ""
    output_dir: str = "output"


@dataclass
class PublisherConfig:
    auto_publish: bool = False


@dataclass
class AppConfig:
    xhs: XhsConfig = field(default_factory=XhsConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    scraper: ScraperConfig = field(default_factory=ScraperConfig)
    content_gen: ContentGenConfig = field(default_factory=ContentGenConfig)
    publisher: PublisherConfig = field(default_factory=PublisherConfig)


def load_config(config_path: Optional[str] = None) -> AppConfig:
    """加载配置文件"""
    if config_path is None:
        config_path = str(Path(__file__).parent.parent / "config.yaml")

    path = Path(config_path)
    if not path.exists():
        return AppConfig()

    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    return AppConfig(
        xhs=XhsConfig(**raw.get("xhs", {})),
        ai=AIConfig(**raw.get("ai", {})),
        scraper=ScraperConfig(**raw.get("scraper", {})),
        content_gen=ContentGenConfig(**raw.get("content_gen", {})),
        publisher=PublisherConfig(**raw.get("publisher", {})),
    )
