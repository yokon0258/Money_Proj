"""主流程调度与CLI入口"""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import click
from loguru import logger

from .config import load_config, AppConfig
from .ai_engine import AIAnalyzer, ContentGenerator
from .preview import generate_preview_html
from .storage import DataStore


def setup_logging(level: str = "INFO"):
    """配置日志"""
    from loguru import logger
    logger.remove()
    logger.add(
        lambda msg: click.echo(msg, err=True),
        level=level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{message}</cyan>",
    )
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    logger.add(
        log_dir / "app_{time:YYYY-MM-DD}.log",
        level="DEBUG",
        rotation="1 day",
        retention="7 days",
        encoding="utf-8",
    )


# ========== 核心流程（静默版，供调度器调用） ==========

async def _analyze(config: AppConfig) -> dict:
    """AI根据关键词生成趋势分析"""
    out_dir = Path(config.content_gen.output_dir)
    analyzer = AIAnalyzer(config.ai)
    logger.info("AI根据关键词生成趋势分析...")
    trending = analyzer.analyze_trending_from_keywords(config.scraper.keywords)

    trend_file = out_dir / "trending_analysis.json"
    trend_file.parent.mkdir(exist_ok=True)
    with open(trend_file, "w", encoding="utf-8") as f:
        json.dump(trending, f, ensure_ascii=False, indent=2)

    logger.info(f"趋势分析完成, 已保存: {trend_file}")
    return trending


async def _generate(config: AppConfig, trending: dict) -> list:
    """AI生成内容，返回GeneratedPost列表"""
    out_dir = Path(config.content_gen.output_dir)
    store = DataStore()
    generator = ContentGenerator(config.ai, config.content_gen)

    angles = trending.get("recommended_angles", [])
    if not angles:
        angles = config.scraper.keywords

    # 如果角度不够每日篇数，循环复用关键词补足
    while len(angles) < config.content_gen.daily_post_limit:
        angles.extend(config.scraper.keywords)

    limit = min(config.content_gen.daily_post_limit, len(angles))
    posts = []
    for angle in angles[:limit]:
        logger.info(f"正在生成内容: {angle}")
        post = generator.generate_post(topic=angle, angle=angle)
        store.save_generated_post(post)
        posts.append(post)
        logger.info(f"  生成完成: {post.title}")

        # 为每条内容创建一个独立文件夹
        safe_title = "".join(c for c in post.title[:20] if c.isalnum() or c in " _-").strip() or "post"
        post_dir = out_dir / f"{datetime.now().strftime('%m%d_%H%M')}_{safe_title}"
        post_dir.mkdir(parents=True, exist_ok=True)

        # 保存文本内容（不含标签，标签在meta.json中）
        content_text = f"{post.title}\n\n{post.content}"
        (post_dir / "content.txt").write_text(content_text, encoding="utf-8")

        # 保存JSON元数据
        meta = {"title": post.title, "content": post.content, "tags": post.tags,
                "created_at": datetime.now().isoformat()}
        (post_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        # 如果image_model被启用，生成图片存入该文件夹
        if config.content_gen.image_model and config.content_gen.image_model.lower() not in ("", "none"):
            # 封面图
            if post.cover_prompt:
                img_data = generator.generate_image(post.cover_prompt)
                if img_data:
                    img_path = post_dir / "cover.png"
                    img_path.write_bytes(img_data)
                    post._image_path = str(img_path)
                    logger.info(f"  封面图已保存: {img_path}")
                else:
                    logger.warning(f"封面图生成失败，跳过封面图（继续后续流程）")

            # 配图
            for j, prompt in enumerate(post.image_prompts[:3]):
                img_data = generator.generate_image(prompt)
                if img_data:
                    img_path = post_dir / f"img{j+1}.png"
                    img_path.write_bytes(img_data)
                    if not hasattr(post, '_extra_images'):
                        post._extra_images = []
                    post._extra_images.append(str(img_path))
                    logger.info(f"  配图{j+1}已保存: {img_path}")
                else:
                    logger.warning(f"配图{j+1}生成失败，跳过该配图（继续后续流程）")
        else:
            logger.debug("图片生成已禁用（image_model=none）")

    return posts


# ========== CLI命令 ==========


# ========== CLI命令 ==========

@click.group()
@click.option("--config", "-c", default="config.yaml", help="配置文件路径")
@click.option("--verbose", "-v", is_flag=True, help="详细日志")
@click.pass_context
def cli(ctx, config, verbose):
    """小红书AI自动发布助手"""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config
    setup_logging("DEBUG" if verbose else "INFO")
    ctx.obj["config"] = load_config(config)


@cli.command()
@click.pass_context
def start(ctx):
    """一键启动：AI分析趋势、生成内容、按时间发布（持续运行）"""
    config = ctx.obj["config"]
    asyncio.run(auto_start(config))


@cli.command()
@click.pass_context
def once(ctx):
    """立即执行一次：分析趋势 -> 生成内容（不发布，仅生成内容）"""
    config = ctx.obj["config"]
    click.echo("立即执行一次完整流程...")

    click.echo("\n[1/2] AI 分析趋势...")
    trending = asyncio.run(_analyze(config))

    click.echo("\n[2/2] AI 生成内容...")
    posts = asyncio.run(_generate(config, trending))

    out_dir = Path(config.content_gen.output_dir)
    click.echo(f"\n完成! 共生成 {len(posts)} 篇，保存在 {out_dir}/ 目录。")
    click.echo("运行 'python -m xhs_ai_publisher preview' 预览内容。")


@cli.command()
@click.pass_context
def preview(ctx):
    """生成内容预览HTML页面，一键复制到小红书发布"""
    import webbrowser
    from pathlib import Path
    config = ctx.obj.get("config") or load_config()
    out_dir = Path(config.content_gen.output_dir)
    html = generate_preview_html(output_dir=str(out_dir))
    if html:
        out_path = out_dir / "preview.html"
        out_path.parent.mkdir(exist_ok=True)
        out_path.write_text(html, encoding="utf-8")
        click.echo(f"预览页面: {out_path.resolve()}")
        webbrowser.open(str(out_path.resolve()))


@cli.command()
@click.pass_context
def init(ctx):
    """初始化项目（生成配置文件模板）"""
    config_path = Path("config.yaml")
    if config_path.exists():
        if not click.confirm("配置文件已存在，是否覆盖？"):
            return

    template = """# 小红书AI自动发布助手 - 配置文件

# ====== 必填项 ======

# 小红书Cookie（从浏览器开发者工具中获取）
xhs:
  cookie: "your_xhs_cookie_here"
  user_agent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
  base_url: "https://www.xiaohongshu.com"

# AI配置（支持OpenAI / DeepSeek / 智谱等兼容接口）
ai:
  provider: "openai"
  api_key: "your_api_key_here"
  base_url: "https://api.openai.com/v1"
  model: "gpt-4o"
  temperature: 0.7
  max_tokens: 4096

# ====== 可选配置（有默认值） ======

# 内容抓取配置
scraper:
  keywords:
    - "美食探店"
    - "旅行攻略"
    - "穿搭分享"
  max_notes_per_keyword: 20
  interval: 3
  proxy: ""

# 内容生成配置
content_gen:
  style: "种草风"
  daily_post_limit: 3
  image_style: "clean, bright, lifestyle photography"
  image_model: "dall-e-3"

# 发布配置
publisher:
  publish_hour_start: 8    # 开始发布时间（小时）
  publish_hour_end: 22     # 停止发布时间（小时）
  auto_publish: false       # true=自动发布, false=仅生成内容
  publish_interval: 60      # 每篇发布间隔（分钟）
"""

    with open(config_path, "w", encoding="utf-8") as f:
        f.write(template)

    click.echo(f"配置文件已生成: {config_path}")
    click.echo("\n使用方法:")
    click.echo("  1. 编辑 config.yaml，填入 xhs.cookie 和 ai.api_key")
    click.echo("  2. 运行 python -m xhs_ai_publisher start")
    click.echo("  3. 完成! 程序会自动按时间发布内容")


def main():
    cli()


def run_generate_and_preview():
    """直接运行生成 + 预览（双击py文件直接使用）"""
    import webbrowser
    config = load_config()
    out_dir = Path(config.content_gen.output_dir)
    asyncio.run(_async_run_once(config))
    # 生成预览页
    html = generate_preview_html(output_dir=str(out_dir))
    if html:
        out_path = out_dir / "preview.html"
        out_path.parent.mkdir(exist_ok=True)
        out_path.write_text(html, encoding="utf-8")
        print(f"\n{'='*50}")
        print(f"预览页面已打开，复制内容到小红书发布吧！")
        print(f"{'='*50}")
        webbrowser.open(str(out_path.resolve()))


async def _async_run_once(config: Optional[AppConfig] = None):
    """单次执行：分析 -> 生成"""
    if config is None:
        config = load_config()
    out_dir = Path(config.content_gen.output_dir)
    print("=" * 50)
    print("  小红书 AI 内容生成器")
    print(f"  关键词: {', '.join(config.scraper.keywords)}")
    print(f"  每日篇数: {config.content_gen.daily_post_limit}")
    print("=" * 50)
    trending = await _analyze(config)
    posts = await _generate(config, trending)
    print(f"\n完成! 共生成 {len(posts)} 篇内容")
    print(f"每篇内容已保存在 {out_dir}/ 下的独立文件夹中")


if __name__ == "__main__":
    # 双击py文件直接运行生成+预览
    run_generate_and_preview()
