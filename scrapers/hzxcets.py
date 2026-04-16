"""bid-scraper-system / scrapers / hzxcets.py - 杭州运达能源爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page
import datetime


class HzxcetsScraper(BaseScraper):
    SITE_ID = "hzxcets"
    SITE_NAME = "杭州运达能源"
    BASE_URL = "https://hzxcets.com"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        # 实际列表页 URL
        url = self.config.get("url", self.BASE_URL + "/cmsgongkaizb/index.html")
        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # 文本解析型：【类型】标题\n所属栏目...发布日期：2026/04/16
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                // 跳过太短或太长的行
                if (line.length < 10 || line.length > 200) continue;
                // 匹配【类型】标题格式（使用中文方括号）
                if (!line.startsWith('【') || !line.includes('】')) continue;

                // 查找发布日期行
                let dateStr = '';
                for (let j = i + 1; j < Math.min(i + 5, lines.length); j++) {
                    const nextLine = lines[j].trim();
                    if (nextLine.includes('发布日期：')) {
                        const match = nextLine.match(/(\d{4}\/\d{2}\/\d{2})/);
                        if (match) {
                            dateStr = match[1].replace(/\//g, '-');
                            break;
                        }
                    }
                }

                if (dateStr) {
                    results.push({
                        title: line,
                        date: dateStr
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

        # 获取链接
        try:
            link_js = r"""() => {
                const links = document.querySelectorAll('a');
                const results = [];
                Array.from(links).forEach(a => {
                    const text = a.innerText.trim();
                    const href = a.getAttribute('href');
                    if (text && text.startsWith('[') && text.includes('】') && href) {
                        results.push({text: text, href: href});
                    }
                });
                return results;
            }"""
            link_elements = page.evaluate(link_js)
        except Exception as e:
            print(f"[{self.SITE_NAME}] 链接提取失败：{e}")
            link_elements = []

        # 创建标题到链接的映射
        link_map = {}
        for link in link_elements:
            text = link['text']
            if text and '】' in text:
                title = text.split('】')[1].trim()
                link_map[text] = link['href']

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
        result["body"] = f"标题：{title}\n日期：{date_str}"
        return result

    def _download_attachments(self, page: Page, folder: Path) -> List[str]:
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
