"""bid-scraper-system / scrapers / jxsggzy.py - 江西省公共资源交易网爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page
import datetime


class JxsggzyScraper(BaseScraper):
    SITE_ID = "jxsggzy"
    SITE_NAME = "江西省公共资源交易网"
    BASE_URL = "https://www.jxsggzy.cn"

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
        # 文本解析型：[标题]\n日期（日期格式：2026-04-16 10:27:16 或 2026-04-16 00:00:00）
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();
                // 跳过太短或太长的行
                if (line.length < 5 || line.length > 200) continue;
                // 跳过导航类
                if (line.includes('首页') || line.includes('交易信息') || line.includes('登录')) continue;
                if (line.includes('发布时间') || line.includes('搜索') || line.includes('项目辖区')) continue;

                // 检查下一行是否是日期（格式：2026-04-16 或 2026-04-16 10:27:16）
                const nextLine = lines[i + 1]?.trim() || '';
                const dateMatch = nextLine.match(/(\d{4}-\d{2}-\d{2})/);
                if (dateMatch && line.length > 5 && !line.match(/^\d{4}-\d{2}-\d{2}/)) {
                    results.push({
                        title: line,
                        date: dateMatch[1]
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
                    if (text && text.length > 10 && text.length < 200 && href) {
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
            if text and len(text) > 10:
                link_map[text] = link['href']

        for item in items:
            title = clean_text(item.get("title", ""))
            if not title or len(title) < 5:
                continue

            date_str = item.get("date", "")
            full_url = ""
            if title in link_map:
                href = link_map[title]
                full_url = urljoin(self.BASE_URL, href) if href and not href.startswith('http') else href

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
        if not url or self.BASE_URL not in url:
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
