"""数据存储模块"""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger

from .scraper import XhsNote
from .ai_engine import GeneratedPost, ContentAnalysis
from .publisher import DraftPost


class DataStore:
    """本地数据持久化"""

    def __init__(self, data_dir: str = "data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.notes_file = self.data_dir / "notes.json"
        self.analysis_file = self.data_dir / "analysis.json"
        self.posts_file = self.data_dir / "posts.json"

    def save_notes(self, notes: list[XhsNote]) -> int:
        """保存抓取的笔记"""
        existing = self.load_notes()
        existing_ids = {n.note_id for n in existing}

        new_notes = [n for n in notes if n.note_id and n.note_id not in existing_ids]
        all_notes = existing + new_notes

        with open(self.notes_file, "w", encoding="utf-8") as f:
            json.dump([n.to_dict() for n in all_notes], f, ensure_ascii=False, indent=2)

        logger.info(f"保存笔记: 新增 {len(new_notes)} 条，总计 {len(all_notes)} 条")
        return len(new_notes)

    def load_notes(self) -> list[XhsNote]:
        """加载已保存的笔记"""
        if not self.notes_file.exists():
            return []

        with open(self.notes_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        return [XhsNote(**item) for item in data]

    def save_analysis(self, note_id: str, analysis: ContentAnalysis):
        """保存分析结果"""
        analyses = self.load_analyses()
        analyses[note_id] = {
            "note_id": note_id,
            "topic": analysis.topic,
            "theme": analysis.theme,
            "target_audience": analysis.target_audience,
            "key_points": analysis.key_points,
            "emotion_tone": analysis.emotion_tone,
            "trending_elements": analysis.trending_elements,
            "summary": analysis.summary,
            "score": analysis.score,
            "created_at": datetime.now().isoformat(),
        }

        with open(self.analysis_file, "w", encoding="utf-8") as f:
            json.dump(analyses, f, ensure_ascii=False, indent=2)

    def load_analyses(self) -> dict:
        """加载分析结果"""
        if not self.analysis_file.exists():
            return {}
        with open(self.analysis_file, "r", encoding="utf-8") as f:
            return json.load(f)

    def save_generated_post(self, post: GeneratedPost) -> str:
        """保存生成的帖子"""
        posts = self.load_generated_posts()
        post_data = {
            "title": post.title,
            "content": post.content,
            "tags": post.tags,
            "cover_prompt": post.cover_prompt,
            "image_prompts": post.image_prompts,
            "source_notes": post.source_notes,
            "created_at": datetime.now().isoformat(),
            "status": "generated",
        }
        posts.append(post_data)

        with open(self.posts_file, "w", encoding="utf-8") as f:
            json.dump(posts, f, ensure_ascii=False, indent=2)

        logger.info(f"已生成帖子: {post.title[:30]}...")
        return post.title

    def load_generated_posts(self) -> list[dict]:
        """加载已生成的帖子"""
        if not self.posts_file.exists():
            return []
        with open(self.posts_file, "r", encoding="utf-8") as f:
            return json.load(f)
