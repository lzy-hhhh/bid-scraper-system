"""bid-scraper-system / scrapers / ctg.py - 中国三峡集团爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page
import datetime


class CtgScraper(BaseScraper):
    SITE_ID = "ctg"
    SITE_NAME = "中国三峡集团"
    BASE_URL = "https://eps.ctg.com.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        url = self.config["url"]
        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # 文本解析型：标题 + 日期
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                // 跳过太短或太长的行
                if (line.length < 10 || line.length > 200) continue;
                // 跳过包含"暂无数据"的行
                if (line.includes('暂无数据')) continue;
                // 跳过包含"更多"的行
                if (line.includes('更多') || line.includes('首页')) continue;

                // 检查下一行是否是日期
                const nextLine = lines[i + 1]?.trim() || '';
                const dateMatch = nextLine.match(/(\d{4}-\d{2}-\d{2})/);
                if (dateMatch && line.length > 5) {
                    results.push({
                        title: line,
                        date: dateMatch[1]
                    });
                }
            }
            return results;
        }"""
        try:
            items = page.evaluate(js_code)
        except Exception as e:
            print(f"[{self.SITE_NAME}] 列表提取失败：{e}")
            return notices

        # 去重
        seen_titles = set()
        unique_items = []
        for item in items:
            title = item.get('title', '')
            if title not in seen_titles:
                seen_titles.add(title)
                unique_items.append(item)

        for item in unique_items:
            title = clean_text(item.get("title", ""))
            if not title or len(title) < 5:
                continue

            date_str = item.get("date", "")
            notices.append(Notice(
                site_id=self.SITE_ID,
                site_name=self.SITE_NAME,
                title=title[:200],
                date_str=date_str,
                url=self.config.get("url", self.BASE_URL),
            ))
        return notices

    def _extract_body(self, page: Page) -> str:
        """提取正文内容"""
        try:
            body = page.locator("body").inner_text()
            return body
        except Exception as e:
            print(f"[{self.SITE_NAME}] 正文提取失败：{e}")
            return ""

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        """处理详情页"""
        result = {"body": "", "attachments": [], "ai_summary": ""}
        # 详情页可能需要登录，返回简单摘要
        result["body"] = f"标题：{title}\n日期：{date_str}"
        return result

    def _download_attachments(self, page: Page, folder: Path) -> List[str]:
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
