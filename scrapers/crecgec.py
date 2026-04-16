"""bid-scraper-system / scrapers / crecgec.py - 鲁班网爬虫"""
from pathlib import Path
from typing import List
from . import BaseScraper, Notice, clean_text
from playwright.sync_api import Page


class CrecrecScraper(BaseScraper):
    """
    鲁班网爬虫

    注意：鲁班网需要登录才能访问公告列表页。
    未登录时访问首页只能看到少量公开数据或跳转到登录页。
    如需完整数据，需要用户提供登录后的 Cookie。
    """
    SITE_ID = "crecgec"
    SITE_NAME = "鲁班网"
    BASE_URL = "https://eproport.crecgec.com"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        url = self.config.get("url", self.BASE_URL)
        page.goto(url, wait_until="networkidle", timeout=self.timeout_ms)
        self.wait_for_spa(page, 5)
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []

        # 文本解析型：类型\n 标题\n 地区\n 分类\n 日期
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];

            // 类型词作为标记
            const typeKeywords = ['招标采购', '询价采购', '中标候选人公示', '中标结果公示', '招募公告', '公告补遗', '结果公示', '公开招标'];

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();

                // 检查是否是类型词
                let isTypeKeyword = false;
                for (const kw of typeKeywords) {
                    if (line === kw) {
                        isTypeKeyword = true;
                        break;
                    }
                }

                if (!isTypeKeyword) continue;

                // 下一行应该是标题
                const titleLine = lines[i + 1]?.trim() || '';
                if (titleLine.length < 5 || titleLine.length > 200) continue;

                // 跳过导航关键词
                if (titleLine.includes('首页') || titleLine.includes('登录') || titleLine.includes('注册')) continue;
                if (titleLine.includes('我是') || titleLine.includes('搜索')) continue;
                if (titleLine.includes('更多') || titleLine.includes('广告') || titleLine.includes('声明')) continue;
                if (titleLine.includes('版权所有') || titleLine.includes('地址') || titleLine.includes('电话')) continue;
                if (titleLine.includes('微信号') || titleLine.includes('All Rights') || titleLine.includes('京 ICP')) continue;

                // 在接下来 1-4 行内查找日期
                let date = null;
                for (let j = 2; j <= 5; j++) {
                    const nextLine = lines[i + j]?.trim() || '';
                    const m = nextLine.match(/(\d{4}-\d{2}-\d{2})$/);
                    if (m) {
                        date = m[1];
                        break;
                    }
                }

                if (date) {
                    results.push({
                        title: titleLine,
                        date: date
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
        seen = set()
        unique_items = []
        for item in items:
            key = (item.get('title', ''), item.get('date', ''))
            if key not in seen:
                seen.add(key)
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
        try:
            body = page.locator("body").inner_text()
            return body
        except Exception as e:
            print(f"[{self.SITE_NAME}] 正文提取失败：{e}")
            return ""

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        result = {"body": "", "attachments": [], "ai_summary": ""}
        result["body"] = f"标题：{title}\n日期：{date_str}"
        return result

    def _download_attachments(self, page: Page, folder: Path) -> List[str]:
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
