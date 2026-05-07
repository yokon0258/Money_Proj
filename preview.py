"""预览启动脚本 - 双击运行或 python preview.py"""
from xhs_ai_publisher.preview import generate_preview_html
from xhs_ai_publisher.config import load_config
from pathlib import Path
import webbrowser

if __name__ == "__main__":
    config = load_config()
    out_dir = Path(config.content_gen.output_dir)
    html = generate_preview_html(output_dir=str(out_dir))
    if html:
        out_path = out_dir / "preview.html"
        out_path.parent.mkdir(exist_ok=True)
        out_path.write_text(html, encoding="utf-8")
        print(f"预览页面已生成: {out_path.resolve()}")
        webbrowser.open(str(out_path.resolve()))
