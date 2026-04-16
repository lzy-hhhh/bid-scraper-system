"""
bid-scraper-system / scrapers / sinopec.py
中国石油化工集团（Sinopec）招标公告爬虫
URL: https://ec.sinopec.com/f/supp/bid/bidNoticeList.do?type=10

探测结论（2026-04-09 实测）：
- 静态 HTML 表格，<table tbody tr> 列表
- 标题在 td 内的 <a> 标签，href 格式：/f/supp/notice/bidNotice.do?id=XXX
- 日期格式：2026/04/09（斜杠分隔）
- 有分页（下一页 / 页码导航）
- 需要过滤没有 href 的行（搜索栏、表头等）
"""

from pathlib import Path
from typing import List

from . import BaseScraper, Notice, clean_text, urljoin
from playwright.sync_api import Page
import re
import datetime


class SinopecScraper(BaseScraper):
    SITE_ID = "sinopec"
    SITE_NAME = "中国石油化工集团"
    BASE = "https://ec.sinopec.com"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        """
        抓取列表页（日期驱动）

        翻页逻辑：
        - 如果 target_date 为 None：翻前 3 页（默认今天 + 昨天）
        - 如果 target_date 有值：翻页直到最早日期 < target_date
        """
        page = self.new_page()
        url = self.config["url"]

        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))

        notices = self._extract(page)

        # 确定翻页策略
        if target_date:
            # 日期驱动：翻页直到最早日期 < target_date
            max_pages = 30  # 安全上限
            pg = 2
            while pg <= max_pages:
                next_url = f"{url}&pageNum={pg}"
                page2 = self.new_page()
                try:
                    page2.goto(next_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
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
            # 默认模式：翻前 3 页（今天 + 昨天）
            for pg in range(2, 4):
                next_url = f"{url}&pageNum={pg}"
                page2 = self.new_page()
                try:
                    page2.goto(next_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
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

        # 使用 table tbody tr 选择器
        rows = page.locator("table tbody tr")
        count = rows.count()

        for i in range(count):
            try:
                row = rows.nth(i)

                # 找第一个 <a> 链接 = 标题
                title_link = row.locator("a").first
                href = title_link.get_attribute("href", timeout=500) or ""

                # 跳过无效链接（javascript 或空）
                if not href or "javascript" in href.lower():
                    continue

                # 跳过外部链接（如 www.sinopecgroup.com）
                if href.startswith("http") and not href.startswith(self.BASE):
                    continue

                title = clean_text(title_link.inner_text(timeout=500))

                # 跳过太短的标题
                if len(title) < 8:
                    continue

                # 日期：最后一个 td，格式 2026/04/09
                last_td = row.locator("td:last-child").inner_text(timeout=500)
                # 匹配日期格式：2026/04/09
                date_match = re.search(r"(\d{4})/(\d{2})/(\d{2})", last_td)
                if not date_match:
                    continue
                # 转换为 YYYY-MM-DD 格式
                date_str = f"{date_match.group(1)}-{date_match.group(2)}-{date_match.group(3)}"

                # 排除分页行
                skip = ["上一页", "下一页", "首页", "末页", "共", "页"]
                if any(s in title for s in skip):
                    continue

                notices.append(Notice(
                    site_id=self.SITE_ID,
                    site_name=self.SITE_NAME,
                    title=title[:200],
                    date_str=date_str,
                    url=urljoin(self.BASE, href),
                ))
            except Exception:
                continue

        return notices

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
            print(f"[Sinopec fetch_detail_full 错误] {url}: {e}")
            return result
        finally:
            page.close()
