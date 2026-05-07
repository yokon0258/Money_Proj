"""小红书笔记数据模型"""

from dataclasses import dataclass, field


@dataclass
class XhsNote:
    """小红书笔记数据模型"""
    note_id: str = ""
    title: str = ""
    content: str = ""
    author: str = ""
    author_id: str = ""
    likes: int = 0
    collects: int = 0
    comments: int = 0
    shares: int = 0
    images: list[str] = field(default_factory=list)
    video_url: str = ""
    tags: list[str] = field(default_factory=list)
    category: str = ""
    url: str = ""
    create_time: str = ""

    def to_dict(self) -> dict:
        return {
            "note_id": self.note_id,
            "title": self.title,
            "content": self.content,
            "author": self.author,
            "likes": self.likes,
            "collects": self.collects,
            "comments": self.comments,
            "shares": self.shares,
            "tags": self.tags,
            "category": self.category,
            "url": self.url,
        }

    @property
    def engagement_score(self) -> float:
        """互动综合评分"""
        return self.likes * 1.0 + self.collects * 2.0 + self.comments * 3.0 + self.shares * 1.5
