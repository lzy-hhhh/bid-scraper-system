"""
bid-scraper-system / utils / notice_folder.py
==============================================
公告文件夹管理：创建文件夹、保存摘要
"""

from pathlib import Path
import re


def sanitize_filename(name: str) -> str:
    """清理文件名中的非法字符，限制长度"""
    if not name:
        return "unnamed"
    # 移除换行符和多余空白
    name = re.sub(r'\s+', ' ', name).strip()
    # 替换非法字符
    safe = re.sub(r'[\\/:*?"<>|]', "_", name)
    # 移除首尾空格和点
    safe = safe.strip(". ")
    # 限制长度
    return safe[:80] if safe else "unnamed"


def get_notice_folder(base_dir: str, site_name: str, date_str: str, title: str) -> Path:
    """
    按公告创建独立文件夹：站点/日期_标题

    参数:
        base_dir: 附件根目录
        site_name: 站点名称
        date_str: 公告日期（如 2026-04-08）
        title: 公告标题

    返回:
        公告文件夹路径
    """
    safe_site = sanitize_filename(site_name)
    safe_title = sanitize_filename(title)[:60]
    folder_name = f"{date_str}_{safe_title}"
    folder_path = Path(base_dir) / safe_site / folder_name
    folder_path.mkdir(parents=True, exist_ok=True)
    return folder_path


def save_ai_summary(folder_path: Path, summary: str, title: str, date_str: str) -> Path:
    """
    保存 AI 摘要到文件

    参数:
        folder_path: 公告文件夹路径
        summary: AI 生成的摘要内容（纯 4 行格式）
        title: 公告标题
        date_str: 公告日期

    返回:
        摘要文件路径
    """
    summary_file = folder_path / "AI 摘要.txt"
    # 直接保存 AI 返回的摘要，不添加额外头部
    summary_file.write_text(summary, encoding="utf-8")
    return summary_file


def get_content_file(folder_path: Path) -> Path:
    """
    获取/创建正文内容文件路径

    用于保存详情页正文（不含附件）
    """
    return folder_path / "正文内容.txt"


def save_body_content(folder_path: Path, body: str, title: str) -> Path:
    """
    保存详情页正文到文件
    """
    body_file = get_content_file(folder_path)
    content = f"""公告标题：{title}

{'='*40}
正文内容
{'='*40}

{body}
"""
    body_file.write_text(content, encoding="utf-8")
    return body_file
