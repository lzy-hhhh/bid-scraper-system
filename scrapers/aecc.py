"""bid-scraper-system / scrapers / aecc.py - 中国航发爬虫"""
from pathlib import Path
from typing import List
from . import BaseScraper, Notice, clean_text
from playwright.sync_api import Page


class AeccScraper(BaseScraper):
    SITE_ID = "aecc"
    SITE_NAME = "中国航发"
    BASE_URL = "https://ebidding.aecc-mall.com"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        url = self.config.get("url", self.BASE_URL + "/cms/channel/ywgg1/index.htm")
        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []

        # 文本解析型：【类型】标题\n 发售中\n 日期
        # 注意：网站使用特殊字体，【可能是私有区字符，用包含】来匹配
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                // 匹配包含】的行，并且长度适中
                if (!line.includes('\u3011')) continue;  // U+3011 is '】'
                if (line.length < 10 || line.length > 200) continue;

                // 跳过导航关键词
                if (line.includes('首页') || line.includes('登录') || line.includes('注册')) continue;
                if (line.includes('变更公告') || line.includes('中标候选人') || line.includes('中标结果')) continue;
                if (line.includes('代理机构') || line.includes('帮助')) continue;
                if (line.includes('位置') || line.includes('当前') || line.includes('Version')) continue;

                // 查找日期（在接下来的 1-3 行内）
                let dateStr = '';
                for (let j = 1; j <= 3; j++) {
                    const nextLine = lines[i + j]?.trim() || '';
                    const dateMatch = nextLine.match(/(\d{4}-\d{2}-\d{2})/);
                    if (dateMatch) {
                        dateStr = dateMatch[1];
                        break;
                    }
                }

                if (dateStr) {
                    // 提取标题（去掉【类型】前缀）
                    const idx = line.indexOf('\u3011');
                    const title = line.substring(idx + 1).trim();
                    // 标题必须包含关键词
                    const hasKeyword = title.includes('项目') || title.includes('招标') ||
                                      title.includes('采购') || title.includes('公告') ||
                                      title.includes('询价') || title.includes('中标');
                    if (title && title.length > 3 && hasKeyword) {
                        results.push({
                            title: title,
                            date: dateStr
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
            if not title or len(title) < 3:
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
