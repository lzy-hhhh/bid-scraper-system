"""
bid-scraper-system / scrapers / chdtp.py
国电投（华电集团）电子商务平台 招标公告爬虫
列表 URL: https://www.chdtp.com/webs/queryWebZbgg.action?zbggType=1&ggtype=2

探测结论（2026-04-09 实测）：
- HTML 表格结构：<table><tr>
- td.td_1 = 公告状态（正在发布）
- td.td_2 = 标题（带链接），href="javascript:toGetContent('zhaobiaogg/2026/04/09/xxx.html')"
- td.td_3 = 业务类型（服务/货物）
- td.td_4 = 日期 [YYYY-MM-DD]
- 详情页 URL: https://www.chdtp.com/staticPage/zhaobiaogg/2026/04/09/xxx.html
  （注意：需要 /staticPage/ 前缀，toGetContent 函数中定义）
- 翻页：&pageNum=2
"""

from pathlib import Path
from typing import List
import time
import re

from . import BaseScraper, Notice, clean_text, urljoin
from playwright.sync_api import Page


class ChdtpScraper(BaseScraper):
    SITE_ID = "chdtp"
    SITE_NAME = "国家电投（华电集团）电子商务平台"
    LIST_URL = "https://www.chdtp.com/webs/queryWebZbgg.action?zbggType=1&ggtype=2"
    BASE_URL = "https://www.chdtp.com"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        """
        抓取列表页（日期驱动）

        翻页逻辑：
        - 如果 target_date 为 None：翻前 3 页（默认今天 + 昨天）
        - 如果 target_date 有值：翻页直到最早日期 < target_date
        """
        page = self.new_page()

        page.goto(self.LIST_URL, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))

        notices = self._extract(page)

        # 确定翻页策略
        if target_date:
            # 日期驱动：翻页直到最早日期 < target_date
            max_pages = 30
            pg = 2
            while pg <= max_pages:
                page2 = self.new_page()
                try:
                    page2.goto(f"{self.LIST_URL}&pageNum={pg}", wait_until="domcontentloaded", timeout=self.timeout_ms)
                    self.wait_for_spa(page2, 4)
                    notices2 = self._extract(page2)
                    if not notices2:
                        break

                    notices.extend(notices2)

                    # 检查这一页最早的日期（最后一条）
                    earliest_date = notices2[-1].date_str
                    if earliest_date < target_date:
                        break

                    pg += 1
                except Exception:
                    break
                finally:
                    page2.close()
        else:
            # 默认模式：翻前 3 页
            for pg in range(2, 4):
                page2 = self.new_page()
                try:
                    page2.goto(f"{self.LIST_URL}&pageNum={pg}", wait_until="domcontentloaded", timeout=self.timeout_ms)
                    self.wait_for_spa(page2, 4)
                    notices2 = self._extract(page2)
                    if not notices2:
                        break
                    notices.extend(notices2)
                except Exception:
                    break
                finally:
                    page2.close()

        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        """从列表页提取公告"""
        notices = []

        # 使用表格行选择器
        rows = page.locator("table tr")
        count = rows.count()

        for i in range(count):
            try:
                row = rows.nth(i)

                # 尝试获取 td_2（标题列）中的链接
                title_link = row.locator("td.td_2 a").first
                href = title_link.get_attribute("href", timeout=500) or ""

                # 跳过没有 href 或 href 不包含 toGetContent 的行
                if not href or "toGetContent" not in href:
                    continue

                # 从 href 中提取路径：javascript:toGetContent('路径')
                path_match = re.search(r"toGetContent\(['\"]([^'\"]+)['\"]\)", href)
                if not path_match:
                    continue
                detail_path = path_match.group(1)

                # 构建完整 URL（添加 /staticPage/ 前缀）
                full_url = f"{self.BASE_URL}/staticPage/{detail_path}"

                # 获取标题
                title = clean_text(title_link.inner_text(timeout=500))
                if len(title) < 5:
                    continue

                # 获取日期（从 td_4）
                date_td = row.locator("td.td_4").first
                date_text = date_td.inner_text(timeout=500)
                date_match = re.search(r"\[(\d{4}-\d{2}-\d{2})\]", date_text)
                if not date_match:
                    continue
                date_str = date_match.group(1)

                # 跳过分页链接
                skip = ["上一页", "下一页", "首页", "末页", "共", "页"]
                if any(s in title for s in skip):
                    continue

                notices.append(Notice(
                    site_id=self.SITE_ID,
                    site_name=self.SITE_NAME,
                    title=title[:200],
                    date_str=date_str,
                    url=full_url,
                ))
            except Exception:
                continue

        return notices

    def _download_attachments(self, page: Page, folder) -> List[str]:
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        """
        处理详情页：打开 URL → 提取整个页面文本 → AI 生成摘要
        """
        result = {"body": "", "attachments": [], "ai_summary": ""}

        if not url:
            return result

        page = self.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            self.wait_for_spa(page, 3)

            # 提取正文（基类统一实现）
            result["body"] = self._extract_body(page)

            # 创建公告文件夹
            notice_folder = None
            if self.attachment_dir and title:
                from utils.notice_folder import get_notice_folder
                notice_folder = get_notice_folder(
                    self.attachment_dir, self.SITE_NAME, date_str or "", title
                )

            # 下载附件
            if notice_folder:
                result["attachments"] = self._download_attachments(page, notice_folder)

            # 生成 AI 摘要
            if self.enable_ai_summary and (result["body"] or result["attachments"]):
                from utils.ai_summarizer import summarize_content
                from utils.notice_folder import save_ai_summary

                content = result["body"]
                if result["attachments"]:
                    from utils.ai_summarizer import read_file_content
                    for att in result["attachments"]:
                        att_content = read_file_content(att)
                        if att_content and not att_content.startswith("["):
                            content += f"\n\n=== 附件内容 ===\n{att_content}"

                if content:
                    result["ai_summary"] = summarize_content(content, title)
                    if notice_folder and result["ai_summary"] and not result["ai_summary"].startswith("["):
                        save_ai_summary(notice_folder, result["ai_summary"], title, date_str or "")

            page.close()
            return result

        except Exception as e:
            print(f"[Chdtp fetch_detail_full 错误] {url}: {e}")
            return result
        finally:
            page.close()
