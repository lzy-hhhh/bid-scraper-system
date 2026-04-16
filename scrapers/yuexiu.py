"""bid-scraper-system / scrapers / yuexiu.py - 越秀地产招采平台爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page


class YuexiuScraper(BaseScraper):
    SITE_ID = "yuexiu"
    SITE_NAME = "越秀地产招采平台"
    BASE_URL = "https://zc.yuexiuproperty.cn"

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
        # 列表结构：table 中的 tr，每行包含链接（标题）和日期
        js_code = r"""() => {
            const table = document.querySelector('table');
            if (!table) return [];
            const rows = table.querySelectorAll('tr');
            const results = [];
            rows.forEach((row, idx) => {
                // 跳过表头
                if (idx === 0) return;
                const link = row.querySelector('a');
                if (!link) return;
                const cells = row.querySelectorAll('td');
                const date = cells.length > 1 ? cells[1].innerText.trim() : '';
                results.push({
                    title: link.innerText.trim(),
                    href: link.href,
                    date: date
                });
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

            # 日期提取
            date_str = item.get("date", "")
            date_match = re.search(r"(\d{4}-\d{2}-\d{2})", date_str)
            if not date_match:
                continue

            href = item.get("href", "")
            full_url = urljoin(self.BASE_URL, href) if href else self.config.get("url", self.BASE_URL)

            notices.append(Notice(
                site_id=self.SITE_ID,
                site_name=self.SITE_NAME,
                title=title[:200],
                date_str=date_match.group(1),
                url=full_url,
            ))
        return notices

    def _extract_body(self, page: Page) -> str:
        """提取正文内容"""
        try:
            # 详情页包含标题、发布日期和招标详情
            title_el = page.locator('[ref*="e11"]').first
            date_el = page.locator('[ref*="e114"]').first
            content_el = page.locator('[ref*="e116"], [ref*="e117"]').first

            body_parts = []
            try:
                title = title_el.inner_text(timeout=2000)
                body_parts.append(f"标题：{title}")
            except:
                pass

            try:
                date = date_el.inner_text(timeout=2000)
                body_parts.append(date)
            except:
                pass

            try:
                content = content_el.inner_text(timeout=2000)
                # 清理文本中的 n（换行符转义）
                content = content.replace('n', '\n').replace('\\n', '\n')
                body_parts.append(f"招标详情：\n{content}")
            except:
                pass

            if body_parts:
                return '\n\n'.join(body_parts)

            # 降级方案：直接获取 body 文本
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
