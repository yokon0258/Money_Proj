"""内容预览与一键复制工具 - 生成HTML预览页面，方便手动发布到小红书"""

import json
import webbrowser
from pathlib import Path
from datetime import datetime

import click
from loguru import logger


def generate_preview_html(posts_file: str = "data/posts.json", output_dir: str = "output") -> str:
    """读取生成的帖子数据（从output/子文件夹），生成便于预览和复制的HTML页面"""

    output_path = Path(output_dir)
    if not output_path.exists():
        click.echo(f"目录不存在: {output_dir}")
        return ""

    # 扫描 output/ 下的子文件夹（每条内容一个文件夹）
    post_dirs = sorted([d for d in output_path.iterdir() if d.is_dir() and d.name != "preview.html"])
    if not post_dirs:
        click.echo("output/ 中未找到内容文件夹，请先生成内容")
        return ""

    cards_html = ""
    for i, post_dir in enumerate(post_dirs):
        meta_file = post_dir / "meta.json"
        content_file = post_dir / "content.txt"
        if not meta_file.exists():
            continue

        with open(meta_file, "r", encoding="utf-8") as f:
            meta = json.load(f)

        title = meta.get("title", post_dir.name)
        content = content_file.read_text(encoding="utf-8") if content_file.exists() else meta.get("content", "")
        tags = meta.get("tags", [])

        # 查找该文件夹下的图片（相对 preview.html 的路径）
        images = sorted([str(p.relative_to(output_path)) for p in post_dir.glob("*.png")])

        tag_str = " ".join(f"#{t}" for t in tags)

        cards_html += f"""
        <div class="post-card" id="post-{i}">
            <div class="post-header">
                <h2 class="post-title">{title}</h2>
                <div class="post-actions">
                    <button class="btn btn-copy" onclick="copyToClipboard('title-{i}', '标题已复制')">复制标题</button>
                    <button class="btn btn-copy-all" onclick="copyFullPost({i})">一键复制全部</button>
                </div>
            </div>
            <div class="post-body">
                <div class="post-content" id="title-{i}" style="display:none">{title}</div>
                <div class="content-text" id="content-{i}">
                    {content.replace(chr(10), '<br>')}
                </div>
                <button class="btn btn-copy" onclick="copyToClipboard('content-{i}', '正文已复制')">复制正文</button>
                <div class="post-tags">
                    <strong>标签：</strong>
                    <span id="tags-{i}">{tag_str}</span>
                    <button class="btn btn-copy btn-sm" onclick="copyToClipboard('tags-{i}', '标签已复制')">复制</button>
                </div>
                <div class="post-footer">
                    <span>生成时间: {meta.get('created_at', '')[:19]}</span>
                    {" | <span class='published'>已发布</span>" if meta.get("status") == "published" else " | <span class='unpublished'>待发布</span>"}
                </div>
            </div>
            {'<div class="post-images"><strong>图片：</strong>' + ''.join(f'<img src="{img}" class="preview-img" onclick="window.open(this.src)">' for img in images[:5]) + '</div>' if images else ''}
        </div>
        """

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>小红书内容预览 - {datetime.now().strftime('%Y-%m-%d %H:%M')}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
            background: #f5f5f5;
            color: #333;
            padding: 20px;
            max-width: 800px;
            margin: 0 auto;
        }}
        h1 {{
            text-align: center;
            color: #ff2442;
            margin-bottom: 10px;
            font-size: 24px;
        }}
        .subtitle {{
            text-align: center;
            color: #999;
            margin-bottom: 30px;
            font-size: 14px;
        }}
        .post-card {{
            background: #fff;
            border-radius: 12px;
            margin-bottom: 24px;
            padding: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
        }}
        .post-header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 16px;
            padding-bottom: 12px;
            border-bottom: 1px solid #eee;
        }}
        .post-title {{
            font-size: 18px;
            color: #333;
            flex: 1;
            margin-right: 12px;
        }}
        .post-actions {{
            display: flex;
            gap: 8px;
            flex-shrink: 0;
        }}
        .btn {{
            padding: 8px 16px;
            border: none;
            border-radius: 6px;
            font-size: 13px;
            cursor: pointer;
            transition: all 0.2s;
        }}
        .btn-copy {{
            background: #f0f0f0;
            color: #333;
        }}
        .btn-copy:hover {{ background: #e0e0e0; }}
        .btn-copy-all {{
            background: #ff2442;
            color: #fff;
        }}
        .btn-copy-all:hover {{ background: #e01e38; }}
        .btn-sm {{ padding: 4px 10px; font-size: 12px; }}
        .content-text {{
            font-size: 15px;
            line-height: 1.8;
            white-space: pre-wrap;
            margin-bottom: 12px;
            padding: 12px;
            background: #fafafa;
            border-radius: 8px;
        }}
        .post-tags {{
            margin-bottom: 12px;
            font-size: 14px;
        }}
        .post-tags span {{
            color: #ff2442;
        }}
        .post-footer {{
            font-size: 12px;
            color: #999;
            margin-top: 8px;
        }}
        .published {{ color: #52c41a; }}
        .unpublished {{ color: #faad14; }}
        .post-images {{
            margin-top: 12px;
            padding-top: 12px;
            border-top: 1px solid #eee;
        }}
        .preview-img {{
            width: 100px;
            height: 100px;
            object-fit: cover;
            border-radius: 8px;
            margin-right: 8px;
            margin-bottom: 8px;
            cursor: pointer;
            border: 1px solid #eee;
            transition: transform 0.2s;
        }}
        .preview-img:hover {{ transform: scale(1.05); }}
        .toast {{
            position: fixed;
            top: 20px;
            left: 50%;
            transform: translateX(-50%);
            background: rgba(0,0,0,0.8);
            color: #fff;
            padding: 10px 24px;
            border-radius: 8px;
            font-size: 14px;
            z-index: 9999;
            display: none;
        }}
        .empty {{ text-align: center; padding: 60px; color: #999; }}
    </style>
</head>
<body>
    <h1>📕 小红书内容预览</h1>
    <p class="subtitle">共 {len(post_dirs)} 篇待发布 · 点击即可复制内容到剪贴板</p>
    <div id="toast" class="toast"></div>
    {cards_html if cards_html else '<div class="empty"><p>暂无待发布内容</p></div>'}

    <script>
        function copyToClipboard(elementId, message) {{
            const text = document.getElementById(elementId).innerText;
            navigator.clipboard.writeText(text).then(() => {{
                showToast(message);
            }});
        }}
        function copyFullPost(index) {{
            const title = document.getElementById(`title-${{index}}`).innerText;
            const content = document.getElementById(`content-${{index}}`).innerText;
            const tags = document.getElementById(`tags-${{index}}`).innerText;
            const full = title + '\\n\\n' + content + '\\n\\n' + tags;
            navigator.clipboard.writeText(full).then(() => {{
                showToast('全部内容已复制！请粘贴到小红书');
            }});
        }}
        function showToast(msg) {{
            const toast = document.getElementById('toast');
            toast.textContent = msg;
            toast.style.display = 'block';
            setTimeout(() => {{ toast.style.display = 'none'; }}, 2000);
        }}
    </script>
</body>
</html>"""
    return html


@click.command()
@click.option("--open", "-o", is_flag=True, default=True, help="生成后自动在浏览器打开")
def preview(open: bool):
    """生成内容预览页面，一键复制到小红书发布"""
    html = generate_preview_html()
    if not html:
        return

    out_path = Path("output/preview.html")
    out_path.parent.mkdir(exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    click.echo(f"✅ 预览页面已生成: {out_path}")
    click.echo(f"   共 {html.count('post-card')} 篇待发布内容")

    if open:
        webbrowser.open(str(out_path.absolute()))
        click.echo("   已自动在浏览器打开")


if __name__ == "__main__":
    preview()
