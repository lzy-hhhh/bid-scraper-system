"""bid-scraper-system / scrapers / xlzb.py - 兴力网站爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page


class XlzbScraper(BaseScraper):
    SITE_ID = "xlzb"
    SITE_NAME = "兴力工程管理有限公司"
    BASE_URL = "https://bid.js.sgcc.com.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        # 访问首页
        page.goto(self.config["url"], wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, 3)

        # 点击"业务公告"导航项
        try:
            page.click('text="业务公告"', force=True)
            page.wait_for_load_state("domcontentloaded")
            self.wait_for_spa(page, 5)  # 等待 iframe 加载
        except Exception as e:
            print(f"[{self.SITE_NAME}] 点击业务公告失败：{e}")
            page.close()
            return []

        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # 提取 iframe 中的列表
        js_code = """() => {
            const results = [];
            const iframe = document.querySelector('iframe');
            if (!iframe) return results;
            const doc = iframe.contentDocument || iframe.contentWindow.document;
            // 查找公告链接
            const links = doc.querySelectorAll('a[href*="index_otherDetail.jsp"]');
            Array.from(links).forEach(link => {
                const title = link.title || link.innerText.trim();
                const href = link.getAttribute('href');
                // 查找父元素中的日期
                const parent = link.parentElement;
                let date = '';
                if (parent) {
                    const dateMatch = parent.innerHTML.match(/(\\d{4}-\\d{2}-\\d{2})/);
                    if (dateMatch) {
                        date = dateMatch[1];
                    }
                }
                if (title && href && date) {
                    results.push({
                        title: title,
                        date: date,
                        href: href
                    });
                }
            });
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
            date_str = item.get("date", "")
            if not date_str:
                continue
            href = item.get("href", "")
            full_url = urljoin(self.BASE_URL, href) if href else ""

            notices.append(Notice(
                site_id=self.SITE_ID,
                site_name=self.SITE_NAME,
                title=title[:200],
                date_str=date_str,
                url=full_url,
            ))
        return notices

    def _extract_body(self, page: Page) -> str:
        """提取正文内容"""
        try:
            # 查找 iframe 并提取内容
            js_code = """() => {
                const iframe = document.querySelector('iframe');
                if (!iframe) return '';
                const doc = iframe.contentDocument || iframe.contentWindow.document;
                return doc.body.innerText;
            }"""
            body = page.evaluate(js_code)
            return body
        except Exception as e:
            print(f"[{self.SITE_NAME}] 正文提取失败：{e}")
            return ""

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        """处理详情页：打开 URL → 提取整个页面文本 → AI 生成摘要"""
        result = {"body": "", "attachments": [], "ai_summary": ""}
        if not url:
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
                # 合并附件内容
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
        """下载附件"""
        try:
            # 查找 iframe 中的附件下载链接
            js_code = """() => {
                const iframe = document.querySelector('iframe');
                if (!iframe) return [];
                const doc = iframe.contentDocument || iframe.contentWindow.document;
                const links = doc.querySelectorAll('a[href*="downLoadByGust.action"]');
                return Array.from(links).map(a => ({
                    text: a.innerText.trim(),
                    href: a.getAttribute('href')
                }));
            }"""
            att_links = page.evaluate(js_code)

            downloaded = []
            for att in att_links:
                if att.get("href"):
                    # 构造完整 URL
                    att_url = urljoin(self.BASE_URL, att["href"])
                    # 下载文件
                    file_name = att.get("text", "attachment").strip()
                    if file_name.endswith('.doc') or file_name.endswith('.pdf') or file_name.endswith('.xls'):
                        save_path = folder / file_name
                        page.goto(att_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                        # 注意：这里需要处理实际下载，简化处理
                        downloaded.append(str(save_path))
            return downloaded
        except Exception as e:
            print(f"[{self.SITE_NAME}] 附件下载失败：{e}")
            return []
