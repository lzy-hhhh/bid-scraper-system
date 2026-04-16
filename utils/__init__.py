"""
bid-scraper-system / utils
==========================
工具模块
"""

from .ai_summarizer import read_file_content, summarize_content, summarize_file
from .smart_attachment_finder import (
    download_attachments,
    download_file,
    AttachmentInfo,
    AttachmentExplorer,
)
from .notice_folder import (
    get_notice_folder,
    save_ai_summary,
    save_body_content,
)

__all__ = [
    "read_file_content",
    "summarize_content",
    "summarize_file",
    "download_attachments",
    "download_file",
    "AttachmentInfo",
    "AttachmentExplorer",
    "get_notice_folder",
    "save_ai_summary",
    "save_body_content",
]