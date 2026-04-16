"""bid-scraper-system / scrapers / youzhicai.py - 优质采爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin, parse_date
from playwright.sync_api import Page, sync_playwright


class YouzhicaiScraper(BaseScraper):
    SITE_ID = "youzhicai"
    SITE_NAME = "优质采"
    BASE_URL = "https://www.youzhicai.com"

    def launch(self):
        """启动浏览器，添加 User-Agent 避免被检测"""
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(
            headless=False,  # 优质采在 headless 模式下无法加载数据
            args=["--disable-blink-features=AutomationHelper"]
        )
        self.ctx = self.browser.new_context(
            locale="zh-CN",
            accept_downloads=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        # 使用 networkidle 等待数据加载完成
        page.goto(self.config["url"], wait_until="networkidle", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # 使用 JS 评估提取列表
        # 列表项结构：<li class="project-li">，标题在 .project-name0 a，日期在 .pub-value0
        js_code = r"""() => {
            const results = [];
            const items = document.querySelectorAll('.project-li');
            Array.from(items).forEach(item => {
                const titleLink = item.querySelector('.project-name0, .project-name');
                const dateEl = item.querySelector('.pub-value0, .pub-date');

                if (!titleLink || !dateEl) return;

                const title = titleLink.innerText.replace(/\s+/g, ' ').trim();
                const href = titleLink.getAttribute('href');
                const date = dateEl.innerText.trim();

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
            # 清理标题（移除"招标 "前缀）
            title = clean_text(item.get("title", ""))
            title = re.sub(r'^招标\s*', '', title)
            if not title or len(title) < 5:
                continue

            # 日期提取
            date_str = item.get("date", "")
            date_match = re.search(r"(\d{4}-\d{2}-\d{2})", date_str)
            if not date_match:
                continue

            href = item.get("href", "")
            full_url = urljoin(self.BASE_URL, href) if href else ""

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
            # 获取整个页面的文本内容
            body = page.locator("body").inner_text()
            # 移除导航、页脚等噪音
            lines = body.split('\n')
            content_lines = []
            in_content = False
            for line in lines:
                line = line.strip()
                # 跳过导航和页脚内容
                if '登录即可查看' in line or '立即登录' in line:
                    continue
                if line in ['首页', '找项目', '找物资', '找企业', '搜索']:
                    continue
                if line.startswith('优质采') and '>' in line:
                    in_content = True
                    continue
                if in_content and line:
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
            page.goto(url, wait_until="networkidle", timeout=self.timeout_ms)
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
