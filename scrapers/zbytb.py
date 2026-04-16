"""bid-scraper-system / scrapers / zbytb.py - 中国招标与采购网爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page
import datetime


class ZbytbScraper(BaseScraper):
    SITE_ID = "zbytb"
    SITE_NAME = "中国招标与采购网"
    BASE_URL = "https://www.zbytb.com"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        # 使用搜索 URL，默认搜索"招标"关键词
        url = self.config["url"]
        if "?key=" not in url:
            # 如果 URL 没有关键词参数，添加默认关键词
            if url.endswith("/search/"):
                url = url + "?key=招标"

        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # 使用 JS 评估提取列表
        # 数据格式：日期 (MM-DD) + 标题 + URL
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];
            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                // 匹配日期格式 MM-DD
                if (line.match(/^\d{2}-\d{2}$/)) {
                    const title = lines[i+1]?.trim() || '';
                    if (title && (title.includes('公告') || title.includes('招标') || title.includes('采购') || title.includes('磋商'))) {
                        results.push({
                            date: line,
                            title: title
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
            link_elements = page.query_selector_all('a[href*="s-zb-"]')
            links = []
            for el in link_elements:
                href = el.get_attribute('href')
                text = el.inner_text()
                if href and text:
                    links.append({'href': href, 'title': text.strip()})
        except Exception as e:
            print(f"[{self.SITE_NAME}] 链接提取失败：{e}")
            links = []

        # 获取今年年份
        current_year = datetime.datetime.now().year

        for i, item in enumerate(items):
            title = clean_text(item.get("title", ""))
            if not title or len(title) < 5:
                continue

            # 日期转换 (MM-DD → YYYY-MM-DD)
            date_str = item.get("date", "")
            date_match = re.match(r"(\d{2})-(\d{2})", date_str)
            if date_match:
                month = date_match.group(1)
                day = date_match.group(2)
                date_str = f"{current_year}-{month}-{day}"

            # 获取对应的链接
            full_url = ""
            if i < len(links):
                full_url = links[i]['href']

            notices.append(Notice(
                site_id=self.SITE_ID,
                site_name=self.SITE_NAME,
                title=title[:200],
                date_str=date_str,
                url=full_url or self.config.get("url", self.BASE_URL),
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
        if not url or "s-zb-" not in url:
            return result
        page = self.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            self.wait_for_spa(page, 3)
            result["body"] = self._extract_body(page)

            # 创建公告文件夹
            notice_folder = None
            if self.attachment_dir and title:
                from utils.notice_folder import get_notice_folder
                notice_folder = get_notice_folder(
                    self.attachment_dir, self.SITE_NAME, date_str or "", title
                )

            # 下载附件
            if notice_folder:
                downloaded, skipped = self._download_attachments(page, notice_folder)
                result["attachments"] = downloaded

            # 生成 AI 摘要
            if self.enable_ai_summary and (result["body"] or result["attachments"]):
                from utils.ai_summarizer import summarize_content, read_file_content
                from utils.notice_folder import save_ai_summary
                content = result["body"]
                for att in result["attachments"]:
                    att_content = read_file_content(att)
                    if att_content and not att_content.startswith("["):
                        content += f"\n\n=== 附件内容 ===\n{att_content}"
                if content:
                    result["ai_summary"] = summarize_content(content, title)
                    if notice_folder and result["ai_summary"] and not result["ai_summary"].startswith("["):
                        save_ai_summary(notice_folder, result["ai_summary"], title, date_str or "")

            return result
        except Exception as e:
            print(f"[{self.SITE_NAME} fetch_detail_full 错误] {url}: {e}")
            return result
        finally:
            if not page.is_closed():
                page.close()

    def _download_attachments(self, page: Page, folder: Path) -> List[str]:
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
