"""bid-scraper-system / scrapers / sgcc_etp.py - 国网公司电子商务平台爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page


class SgccEtpScraper(BaseScraper):
    SITE_ID = "sgcc_etp"
    SITE_NAME = "国网公司电子商务平台"
    BASE_URL = "https://sgccetp.com.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        page.goto(self.config["url"], wait_until="domcontentloaded", timeout=self.timeout_ms)
        # 这个网站需要较长时间加载数据
        import time
        time.sleep(10)
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # 使用 JS 评估提取列表
        js_code = r"""() => {
            const results = [];
            // 查找表格中的行（排除表头）
            const rows = document.querySelectorAll('table tr');
            Array.from(rows).forEach(row => {
                const cells = row.querySelectorAll('cell, td, [role="cell"]');
                if (cells.length < 2) return;

                // 第一列是项目名称，第二列是日期
                const firstCell = cells[0];
                const link = firstCell.querySelector('a');
                if (!link) return;

                const title = link.innerText.trim();
                const href = link.getAttribute('href');

                // 查找日期（在第二列或同行中）
                let date = '';
                for (let i = 1; i < cells.length; i++) {
                    const cellText = cells[i].innerText;
                    const dateMatch = cellText.match(/(\d{4}-\d{2}-\d{2})/);
                    if (dateMatch) {
                        date = dateMatch[1];
                        break;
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
            # URL 格式：#/doc/doci-bid/ID/old 或 #/doc/doci-win/ID/old
            full_url = urljoin(self.BASE_URL + "/portal/", href) if href else ""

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
            # 获取整个页面的文本内容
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
        """下载附件"""
        try:
            # 查找"下载公告文件"链接
            js_code = """() => {
                const links = document.querySelectorAll('a[href*="javascript:"]');
                const result = [];
                Array.from(links).forEach(link => {
                    const text = link.innerText.trim();
                    if (text.includes('下载') || text.includes('公告')) {
                        result.push({
                            text: text,
                            onclick: link.getAttribute('onclick') || link.getAttribute('href')
                        });
                    }
                });
                return result;
            }"""
            att_links = page.evaluate(js_code)

            downloaded = []
            for att in att_links:
                # 这里需要根据实际网站逻辑处理下载
                pass
            return downloaded
        except Exception as e:
            print(f"[{self.SITE_NAME}] 附件下载失败：{e}")
            return []
