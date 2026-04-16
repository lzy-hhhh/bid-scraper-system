"""bid-scraper-system / scrapers / chnenergy.py - 国能 e 招爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page
import datetime


class ChnenergyScraper(BaseScraper):
    SITE_ID = "chnenergy"
    SITE_NAME = "国能 e 招"
    BASE_URL = "https://www.chnenergybidding.com.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        # 实际列表页 URL 是 /bidweb/
        url = self.config.get("url", self.BASE_URL + "/bidweb/")
        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # 文本解析型：CEZB 编号 标题\nMM-DD（无年份，需要补充当前年份）
        # 注意：编码问题可能导致乱码，但 CEZB 编号和日期是 ASCII 可识别的
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];
            const currentYear = new Date().getFullYear();

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                // 跳过太短或太长的行
                if (line.length < 10 || line.length > 300) continue;
                // 跳过导航类（只过滤纯导航，不过滤包含导航词的公告）
                if (line === '首页' || line === '公告信息' || line === '帮助中心') continue;
                if (line === '更多' || line.includes('更多 >')) continue;
                if (line === '今日开标' || line === '本周公告' || line === '今日公告') continue;
                // 跳过开标时间表头
                if (line.includes('时间') && line.includes('地点')) continue;
                // 跳过纯数字行
                if (line.match(/^\d+$/)) continue;

                // 检查是否是 CEZB 编号开头的公告行
                if (!line.startsWith('CEZB')) continue;

                // 检查下一行是否是日期（格式：MM-DD）
                const nextLine = lines[i + 1]?.trim() || '';
                const dateMatch = nextLine.match(/^(\d{2}-\d{2})$/);
                if (dateMatch) {
                    // 提取标题（去掉 CEZB 编号前缀）
                    const title = line.replace(/^CEZB\d+\s*/, '').trim();
                    if (title && title.length > 5) {
                        results.push({
                            title: title,
                            date: currentYear + '-' + dateMatch[1]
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

        # 去重（有些公告重复出现）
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
        result["body"] = f"标题：{title}\n日期：{date_str}"
        return result

    def _download_attachments(self, page: Page, folder: Path) -> List[str]:
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
