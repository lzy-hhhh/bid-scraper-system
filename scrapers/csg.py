"""bid-scraper-system / scrapers / csg.py - 南方电网爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page


class CsgScraper(BaseScraper):
    SITE_ID = "csg"
    SITE_NAME = "南方电网"
    BASE_URL = "https://www.bidding.csg.cn"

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
        js_code = """() => {
            const results = [];
            // 第二个 ul 是公告列表
            const lists = document.querySelectorAll('ul');
            if (lists.length < 2) return results;
            const list = lists[1];
            const items = list.querySelectorAll('li');
            Array.from(items).forEach(item => {
                const links = item.querySelectorAll('a');
                // 找第三个链接（标题链接），格式为 /zbgg/ID.jhtml 或 /fzbgg/ID.jhtml
                let titleLink = null;
                for (let i = 0; i < links.length; i++) {
                    const href = links[i].getAttribute('href');
                    if (href && (href.includes('/zbgg/') || href.includes('/fzbgg/')) && href.match(/\\/\\w+\\/\\d+\\.jhtml/)) {
                        titleLink = links[i];
                        break;
                    }
                }
                if (!titleLink) return;

                // 提取日期（格式：| 2026-04-15）
                const text = item.innerText;
                const dateMatch = text.match(/(\\d{4}-\\d{2}-\\d{2})/);
                if (!dateMatch) return;

                results.push({
                    title: titleLink.innerText.trim(),
                    date: dateMatch[1],
                    href: titleLink.getAttribute('href')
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
            # 获取整个页面的文本内容
            body = page.locator("body").inner_text()
            # 移除头部和尾部导航
            lines = body.split('\n')
            content_lines = []
            in_content = False
            for line in lines:
                line = line.strip()
                # 跳过导航相关文本
                if any(kw in line for kw in ['首页', '采购公告', '零星采购', '通知公告', '政策法规', '下载中心', '关于我们']):
                    continue
                if '上一篇：' in line or '下一篇：' in line:
                    in_content = False
                    continue
                if line and in_content:
                    content_lines.append(line)
                # 从标题开始认为是正文
                if line.startswith('20') and '招标公告' in line:
                    in_content = True
                    content_lines.append(line)
            return '\n'.join(content_lines)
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
        """下载附件（南方电网一般无附件）"""
        return []
