"""bid-scraper-system / scrapers / minmetals.py - 中国五矿爬虫"""
from pathlib import Path
from typing import List
import re
from . import BaseScraper, Notice, clean_text, urljoin
from playwright.sync_api import Page


class MinmetalsScraper(BaseScraper):
    """
    中国五矿集团有限公司供应链管理平台爬虫

    注意：该网站需要登录才能访问公告列表页。
    未登录时访问会跳转到登录页。
    如需完整数据，需要用户提供登录后的 Cookie 或使用持久化浏览器上下文。
    """
    SITE_ID = "minmetals"
    SITE_NAME = "中国五矿"
    BASE_URL = "https://ec.minmetals.com.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        url = self.config.get("url", self.BASE_URL + "/open/home/purchase-info?tabIndex=0")
        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 8))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []

        # 文本解析型：从 body 文本中提取公告信息
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];

            // 日期正则
            const datePattern = /(\d{4}-\d{2}-\d{2})/;

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();

                // 长度过滤
                if (line.length < 10 || line.length > 300) continue;

                // 跳过导航关键词和登录提示
                if (line.includes('首页') || line.includes('登录') || line.includes('注册')) continue;
                if (line.includes('更多') || line.includes('全部') || line.includes('分类')) continue;
                if (line.includes('位置') || line.includes('当前') || line.includes('导航')) continue;
                if (line.includes('请登录') || line.includes('账号') || line.includes('密码')) continue;

                // 查找日期
                let dateStr = '';
                for (let j = 0; j <= 3; j++) {
                    const checkLine = lines[i + j]?.trim() || '';
                    const dateMatch = datePattern.exec(checkLine);
                    if (dateMatch) {
                        dateStr = dateMatch[1];
                        break;
                    }
                }

                if (dateStr) {
                    results.push({
                        title: line.replace(datePattern, '').trim(),
                        date: dateStr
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

        # 去重
        seen = set()
        unique_items = []
        for item in items:
            key = (item.get('title', ''), item.get('date', ''))
            if key not in seen:
                seen.add(key)
                unique_items.append(item)

        for item in unique_items:
            title = clean_text(item.get("title", ""))
            if not title or len(title) < 5:
                continue

            # 标题必须包含关键词
            if not any(kw in title for kw in ['招标', '采购', '公告', '询价', '中标', '公示']):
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
        try:
            body = page.locator("body").inner_text()
            return body
        except Exception as e:
            print(f"[{self.SITE_NAME}] 正文提取失败：{e}")
            return ""

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        result = {"body": "", "attachments": [], "ai_summary": ""}

        if not url or url == self.BASE_URL:
            result["body"] = f"标题：{title}\n日期：{date_str}"
            return result

        page = self.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            self.wait_for_spa(page, 3)
            result["body"] = self._extract_body(page)

            notice_folder = None
            if self.attachment_dir and title:
                from utils.notice_folder import get_notice_folder
                notice_folder = get_notice_folder(
                    self.attachment_dir, self.SITE_NAME, date_str or "", title
                )

            if notice_folder:
                downloaded = self._download_attachments(page, notice_folder)
                result["attachments"] = downloaded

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
            result["body"] = f"标题：{title}\n日期：{date_str}"
            return result
        finally:
            try:
                if not page.is_closed():
                    page.close()
            except Exception:
                pass

    def _download_attachments(self, page, folder) -> List[str]:
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
