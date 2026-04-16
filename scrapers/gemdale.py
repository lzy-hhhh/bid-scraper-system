"""bid-scraper-system / scrapers / gemdale.py - 金地集团电子商务平台爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page


class GemdaleScraper(BaseScraper):
    SITE_ID = "gemdale"
    SITE_NAME = "金地集团电子商务平台"
    BASE_URL = "https://ecp.gemdale.com"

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
        # 列表结构：body text 中包含所有数据，每条公告格式为：
        # 日
        # 年月
        # 标题
        # 截止日期：YYYY-MM-DD HH:MM:MM   阅读详情
        js_code = r"""() => {
            const text = document.body.innerText;
            const lines = text.split('\n').filter(l => l.trim());
            const results = [];
            let i = 0;
            while (i < lines.length) {
                // 跳过"项目招标公告"标题
                if (lines[i].includes('项目招标公告')) {
                    i++;
                    continue;
                }
                // 匹配格式：日 (2 位数字) + 年月 (YYYY.MM 格式)
                if (/^\d{2}$/.test(lines[i]?.trim()) && /^\d{4}\.\d{2}$/.test(lines[i+1]?.trim())) {
                    const day = lines[i].trim();
                    const ym = lines[i+1].trim();
                    const title = lines[i+2]?.trim() || '';
                    const deadlineLine = lines[i+3]?.trim() || '';

                    // 只提取包含"招标"或"工程"的公告
                    if (title.includes('招标') || title.includes('工程') || title.includes('合同')) {
                        const dateMatch = deadlineLine.match(/(\d{4}-\d{2}-\d{2})/);
                        results.push({
                            day: day,
                            ym: ym,
                            title: title,
                            deadline: dateMatch ? dateMatch[1] : '',
                            fullText: title + '\n截止日期:' + deadlineLine
                        });
                        i += 4;
                    } else {
                        i++;
                    }
                } else {
                    i++;
                }
            }
            return results;
        }"""
        try:
            items = page.evaluate(js_code)
        except Exception as e:
            print(f"[{self.SITE_NAME}] 列表提取失败：{e}")
            return notices

        for item in items:
            title = clean_text(item.get("title", ""))
            if not title or len(title) < 5:
                continue

            # 使用截止日期作为日期
            date_str = item.get("deadline", "")
            if not date_str:
                # 尝试从 ym 和 day 构造日期
                ym = item.get("ym", "")
                day = item.get("day", "")
                if ym and day:
                    date_match = re.search(r"(\d{4})\.(\d{2})", ym)
                    if date_match:
                        date_str = f"{date_match.group(1)}-{date_match.group(2)}-{day}"

            if not date_str:
                continue

            notices.append(Notice(
                site_id=self.SITE_ID,
                site_name=self.SITE_NAME,
                title=title[:200],
                date_str=date_str,
                url=self.config.get("url", self.BASE_URL),
            ))
        return notices

    def _extract_body(self, page: Page) -> str:
        """提取正文内容 - 对于金地集团，整个页面文本即为正文"""
        try:
            body = page.locator("body").inner_text()
            return body
        except Exception as e:
            print(f"[{self.SITE_NAME}] 正文提取失败：{e}")
            return ""

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        """处理详情页：金地集团详情页可能需要登录，返回简单摘要"""
        result = {"body": "", "attachments": [], "ai_summary": ""}

        # 如果有标题和日期，基于这些信息生成简单摘要
        if title and date_str:
            result["body"] = f"公告标题：{title}\n发布日期：{date_str}\n来源：{self.SITE_NAME}"

        return result
