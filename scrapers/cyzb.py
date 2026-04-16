"""bid-scraper-system / scrapers / cyzb.py - 苏电产业智慧采购平台爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page


class CyzbScraper(BaseScraper):
    SITE_ID = "cyzb"
    SITE_NAME = "苏电产业智慧采购平台"
    BASE_URL = "https://bid.js.sgcc.com.cn"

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
        # 数据在 body text 中，每条公告格式为：
        # 标题
        # 发布单位 + 日期时间
        js_code = r"""() => {
            const text = document.body.innerText;
            const lines = text.split('\n').filter(l => l.trim());
            const results = [];
            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                // 跳过导航文本和太短/太长的行
                if (line.length < 10 || line.length > 200) continue;
                if (line.includes('首页') || line.includes('请选择') || line.includes('请输入')) continue;

                // 匹配公告类型
                if (line.includes('招标公告') || line.includes('竞谈公告') ||
                    line.includes('通知') || line.includes('公示') ||
                    line.includes('招标') || line.includes('采购')) {
                    // 下一行通常包含日期
                    const nextLine = lines[i + 1] || '';
                    const dateMatch = nextLine.match(/(\d{4}-\d{2}-\d{2})/);
                    results.push({
                        title: line,
                        date: dateMatch ? dateMatch[1] : ''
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

        for item in items:
            title = clean_text(item.get("title", ""))
            if not title or len(title) < 5:
                continue

            # 日期提取
            date_str = item.get("date", "")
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
        """提取正文内容"""
        try:
            body = page.locator("body").inner_text()
            return body
        except Exception as e:
            print(f"[{self.SITE_NAME}] 正文提取失败：{e}")
            return ""

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        """处理详情页：苏电产业平台使用前端路由，详情页可能需要特殊处理"""
        result = {"body": "", "attachments": [], "ai_summary": ""}

        # 基于标题和日期生成简单摘要
        if title and date_str:
            result["body"] = f"公告标题：{title}\n发布日期：{date_str}\n来源：{self.SITE_NAME}"

        return result
