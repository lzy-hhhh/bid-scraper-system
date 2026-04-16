"""bid-scraper-system / scrapers / cgnpc.py - 中广核电子商务平台爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page
import datetime


class CgnpcScraper(BaseScraper):
    SITE_ID = "cgnpc"
    SITE_NAME = "中广核电子商务平台"
    BASE_URL = "https://ecp.cgnpc.com.cn"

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
        # 直接提取 .zbnr_left 中的链接
        # 每条公告格式：[状态]\n标题\n招标人：xxx 招标编号：CGN-xxx
        try:
            link_js = r"""() => {
                const links = document.querySelectorAll('.zbnr_left a');
                const results = [];
                Array.from(links).forEach(a => {
                    const text = a.innerText.trim();
                    const href = a.getAttribute('href');
                    if (text && href && !href.startsWith('javascript')) {
                        // 提取标题（第二行，去掉状态标记）
                        const lines = text.split('\n').filter(l => l.trim());
                        let title = '';
                        for (let line of lines) {
                            line = line.trim();
                            if (!line.startsWith('[') && line.length > 5 && !line.includes('招标人')) {
                                title = line;
                                break;
                            }
                        }
                        if (title) {
                            results.push({title: title, href: href});
                        }
                    }
                });
                return results;
            }"""
            link_elements = page.evaluate(link_js)
        except Exception as e:
            print(f"[{self.SITE_NAME}] 链接提取失败：{e}")
            link_elements = []

        for link in link_elements:
            title = clean_text(link.get("title", ""))
            if not title or len(title) < 5:
                continue

            # 跳过变更公告
            if "[变更公告]" in title:
                continue

            href = link.get("href", "")
            full_url = urljoin(self.BASE_URL, href) if href and not href.startswith('http') else href

            notices.append(Notice(
                site_id=self.SITE_ID,
                site_name=self.SITE_NAME,
                title=title[:200],
                date_str="",  # 列表页无日期，详情页提取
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
        if not url or self.BASE_URL not in url:
            return result
        page = self.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            self.wait_for_spa(page, 3)
            result["body"] = self._extract_body(page)

            # 从正文提取日期
            date_match = re.search(r"(\d{4}-\d{2}-\d{2})", result["body"])
            if date_match and not date_str:
                date_str = date_match.group(1)

            # 创建公告文件夹
            notice_folder = None
            if self.attachment_dir and title:
                from utils.notice_folder import get_notice_folder
                notice_folder = get_notice_folder(
                    self.attachment_dir, self.SITE_NAME, date_str or "", title
                )

            # 下载附件
            if notice_folder:
                from utils.smart_attachment_finder import download_attachments
                downloaded, skipped = download_attachments(
                    page, str(notice_folder), self.BASE_URL, max_files=5
                )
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
