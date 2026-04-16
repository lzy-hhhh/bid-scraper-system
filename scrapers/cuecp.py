"""bid-scraper-system / scrapers / cuecp.py - 中国联通电子商务平台爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page
import datetime


class CuecpScraper(BaseScraper):
    SITE_ID = "cuecp"
    SITE_NAME = "中国联通电子商务平台"
    BASE_URL = "https://www.cuecp.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        url = self.config["url"]
        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 8))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # SPA 型：格式为 MM-DD\n年份\n标题
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];
            const currentYear = new Date().getFullYear();

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                // 匹配 MM-DD 格式
                const dateMatch = line.match(/^(\d{2})-(\d{2})$/);
                if (dateMatch) {
                    const mm = dateMatch[1];
                    const dd = dateMatch[2];
                    // 下一行是年份
                    const yearLine = lines[i + 1]?.trim() || '';
                    const title = lines[i + 2]?.trim() || '';

                    if (yearLine.match(/^\d{4}$/) && title && title.length > 5) {
                        results.push({
                            title: title,
                            date: `${yearLine}-${mm}-${dd}`
                        });
                    }
                }
            }
            return results;
        }"""
        try:
            items = page.evaluate(js_code)
        except Exception as e:
            print(f"[{self.SITE_NAME}] 列表提取失败：{e}")
            return notices

        # 获取链接
        try:
            link_js = r"""() => {
                const links = document.querySelectorAll('a');
                const results = [];
                Array.from(links).forEach(a => {
                    const text = a.innerText.trim();
                    const href = a.getAttribute('href');
                    if (text && text.length > 10 && text.includes('项目') && href) {
                        results.push({text: text, href: href});
                    }
                });
                return results;
            }"""
            link_elements = page.evaluate(link_js)
        except Exception as e:
            print(f"[{self.SITE_NAME}] 链接提取失败：{e}")
            link_elements = []

        # 简化处理：所有公告使用同一个 URL
        for item in items:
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
