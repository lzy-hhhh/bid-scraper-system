"""bid-scraper-system / scrapers / chinatelecom.py - 中国电信阳光采购爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page


class ChinatelecomScraper(BaseScraper):
    SITE_ID = "chinatelecom"
    SITE_NAME = "中国电信阳光采购网"
    BASE_URL = "https://caigou.chinatelecom.com.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        page.goto(self.config["url"], wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # 使用 JS 评估提取列表
        # 列表结构：第二个 table 中的 tr，每行包含 4 个单元格
        # 标题、起始时间、截止时间、发布日期
        js_code = r"""() => {
            const results = [];
            const tables = document.querySelectorAll('table');
            if (tables.length < 2) return results;

            const dataTable = tables[1];
            const rows = dataTable.querySelectorAll('tr');

            Array.from(rows).forEach((row, idx) => {
                // 跳过表头
                if (idx === 0) return;

                const cells = row.children;
                if (cells.length < 4) return;

                const title = cells[0].innerText.replace(/\n/g, ' ').trim();
                const startDate = cells[1].innerText.trim();
                const endDate = cells[2].innerText.trim();
                const publishDate = cells[3].innerText.trim();

                if (title && publishDate) {
                    results.push({
                        title: title,
                        startDate: startDate,
                        endDate: endDate,
                        publishDate: publishDate
                    });
                }
            });
            return results;
        }"""
        try:
            items = page.evaluate(js_code)
        except Exception as e:
            print(f"[{self.SITE_NAME}] 列表提取失败：{e}")
            return notices

        for item in items:
            # 清理标题（保留地区前缀如【广东】）
            title = clean_text(item.get("title", ""))
            if not title or len(title) < 5:
                continue

            # 日期提取：使用发布日期
            date_str = item.get("publishDate", "")
            date_match = re.search(r"(\d{4}-\d{2}-\d{2})", date_str)
            if not date_match:
                continue

            # URL 构造：目前直接使用列表页 URL
            # 详情页需要前端路由，暂时无法直接访问
            full_url = self.config.get("url", self.BASE_URL)

            notices.append(Notice(
                site_id=self.SITE_ID,
                site_name=self.SITE_NAME,
                title=title[:200],
                date_str=date_match.group(1),
                url=full_url,
            ))
        return notices

    def _extract_body(self, page: Page) -> str:
        """提取正文内容 - 对于中国电信，整个页面文本即为正文"""
        try:
            body = page.locator("body").inner_text()
            return body
        except Exception as e:
            print(f"[{self.SITE_NAME}] 正文提取失败：{e}")
            return ""

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        """处理详情页：由于中国电信使用前端路由，直接返回空内容"""
        # 中国电信阳光采购网的详情页需要前端交互，暂时无法直接访问
        # 返回列表页提取的信息已足够 AI 生成摘要
        result = {"body": "", "attachments": [], "ai_summary": ""}

        # 如果有标题和日期，可以基于这些信息生成简单摘要
        if title and date_str:
            result["body"] = f"公告标题：{title}\n发布日期：{date_str}\n来源：{self.SITE_NAME}"

        return result
