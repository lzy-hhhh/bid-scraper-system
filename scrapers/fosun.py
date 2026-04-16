"""bid-scraper-system / scrapers / fosun.py - 豫园股份爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page
import datetime


class FosunScraper(BaseScraper):
    SITE_ID = "fosun"
    SITE_NAME = "豫园股份"
    BASE_URL = "https://ep.fosunproperty.com:8888"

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
        # 表格型：序号\t标题\t发布日期\t截止时间\t类别\t主体
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                // 跳过表头
                if (line.includes('序号') && line.includes('招标预告')) continue;
                if (line.includes('供应商登录')) continue;
                // 跳过共 xx 条
                if (line.startsWith('共')) continue;
                if (line.includes('上一页') || line.includes('下一页')) continue;

                // 匹配制表符分隔的行，包含日期
                const dateMatch = line.match(/(\d{4}-\d{2}-\d{2})/);
                if (dateMatch && line.length > 20 && line.length < 200 && line.includes('\t')) {
                    const parts = line.split('\t');
                    if (parts.length >= 2) {
                        results.push({
                            title: parts[1].trim(),
                            date: dateMatch[1]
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
                    if (text && text.length > 10 && text.length < 100 && href) {
                        results.push({text: text, href: href});
                    }
                });
                return results;
            }"""
            link_elements = page.evaluate(link_js)
        except Exception as e:
            print(f"[{self.SITE_NAME}] 链接提取失败：{e}")
            link_elements = []

        # 创建标题到链接的映射（简化处理）
        link_map = {}
        for link in link_elements:
            text = link['text']
            if text and len(text) > 10:
                link_map[text] = link['href']

        for item in items:
            title = clean_text(item.get("title", ""))
            if not title or len(title) < 5:
                continue

            date_str = item.get("date", "")
            # 豫园详情页可能需要登录，先不处理链接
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
        # 豫园可能需要登录，暂时返回列表页数据
        result["body"] = f"标题：{title}\n发布日期：{date_str}"
        return result

    def _download_attachments(self, page: Page, folder: Path) -> List[str]:
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
