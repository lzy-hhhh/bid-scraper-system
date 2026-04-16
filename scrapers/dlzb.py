"""bid-scraper-system / scrapers / dlzb.py - 上海地铁采购 ( dlzb 聚合网) 爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page


class DlzbScraper(BaseScraper):
    SITE_ID = "dlzb"
    SITE_NAME = "上海地铁采购 (dlzb)"
    BASE_URL = "https://zbcc.dlzb.com"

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
        # 列表项结构：<li><a href="...">标题</a><span>类型</span></li>
        # 日期信息在页面的"更新时间：YYYY-MM-DD"，每条公告没有单独日期
        js_code = r"""() => {
            const results = [];
            const links = document.querySelectorAll('a[href*="/d-zb-"]');

            // 获取页面顶部的更新时间
            let pageDate = '';
            const dateEl = document.querySelector('.mtitle p span');
            if (dateEl) {
                const text = dateEl.innerText;
                const match = text.match(/(\d{4}-\d{2}-\d{2})/);
                if (match) pageDate = match[1];
            }

            Array.from(links).forEach(link => {
                const title = link.innerText.trim();
                const href = link.href;

                if (title && href) {
                    results.push({
                        title: title,
                        date: pageDate,  // 使用页面更新日期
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
            # 清理标题（移除重复部分）
            title = clean_text(item.get("title", ""))
            # 标题通常重复两次，取前一半
            if len(title) > 20:
                half = len(title) // 2
                if title[:half] == title[half:]:
                    title = title[:half]

            if not title or len(title) < 5:
                continue

            # 日期提取
            date_str = item.get("date", "")
            date_match = re.search(r"(\d{4}-\d{2}-\d{2})", date_str)
            if not date_match:
                # 使用今天作为默认日期
                import datetime
                date_str = datetime.date.today().strftime("%Y-%m-%d")
            else:
                date_str = date_match.group(1)

            href = item.get("href", "")
            full_url = href  # 链接已经是完整 URL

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
            body = page.locator("body").inner_text()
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
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
