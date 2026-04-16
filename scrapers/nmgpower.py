"""
bid-scraper-system / scrapers / nmgpower.py
内蒙古电力集团电子商务系统爬虫
URL: http://impc.e-bidding.org/nmcms/category/bulletinList.html?dates=300&categoryId=88&page=1

结构分析（2026-04-12 实测）：
- 列表页：ul.news-list li，每条是一个 a 标签包裹完整内容
- 标题：h1 标签内的文本
- 日期：.newsDate div 内，格式 YYYY-MM/DD（分两行显示）
- 详情页链接：a 标签的 href，格式：/biddingBulletin/YYYY-MM-DD/xxx.html
- 翻页：URL 参数 page=1, page=2...
- 无需登录
"""

from pathlib import Path
from typing import List
import re
import datetime

from . import BaseScraper, Notice, clean_text, urljoin
from playwright.sync_api import Page


class NmgpowerScraper(BaseScraper):
    SITE_ID = "nmgpower"
    SITE_NAME = "内蒙古电力集团电子商务系统"
    BASE_URL = "http://impc.e-bidding.org"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        """
        抓取列表页（日期驱动）

        翻页逻辑：
        - 如果 target_date 为 None：翻前 5 页
        - 如果 target_date 有值：翻页直到最早日期 < target_date
        """
        page = self.new_page()
        base_url = self.config["url"]

        page.goto(base_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))

        notices = self._extract(page)

        # 确定翻页策略
        stop_date = target_date if target_date else (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")

        # 翻页抓取更多
        pg = 2
        max_pages = 30
        while pg <= max_pages:
            # URL 格式：...&page=N
            if "page=" in base_url:
                next_url = re.sub(r"page=\d+", f"page={pg}", base_url)
            else:
                next_url = f"{base_url}&page={pg}"

            page2 = self.new_page()
            try:
                page2.goto(next_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                self.wait_for_spa(page2, 4)

                notices2 = self._extract(page2)
                if not notices2:
                    break

                notices.extend(notices2)

                # 检查这一页最早的日期
                if notices2:
                    earliest_date = notices2[-1].date_str
                    if earliest_date < stop_date:
                        break

                pg += 1
            except Exception:
                break
            finally:
                page2.close()

        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        """从列表页提取公告"""
        notices = []

        # 使用 JavaScript 评估获取所有 li 元素
        try:
            items = page.evaluate('''() => {
                const results = [];
                // 查找所有包含公告的 li 元素
                const lis = document.querySelectorAll("ul.news-list li, .news-list li, li:has(a[href*='biddingBulletin'])");

                lis.forEach(li => {
                    const a = li.querySelector("a");
                    if (!a) return;

                    const href = a.getAttribute("href");
                    const h1 = a.querySelector("h1");
                    const title = h1 ? h1.innerText.trim() : a.innerText.trim();

                    // 提取日期
                    const newsDate = a.querySelector(".newsDate");
                    let dateStr = "";
                    if (newsDate) {
                        const dateText = newsDate.innerText.trim();
                        // 日期格式：分两行显示 "2026" 和 "04/09"
                        const parts = dateText.split(/\\s+/);
                        if (parts.length >= 2) {
                            const year = parts[0].trim();
                            const md = parts[1].trim().replace("/", "-");
                            if (year.match(/^\\d{4}$/) && md.match(/^\\d{2}-\\d{2}$/)) {
                                dateStr = `${year}-${md}`;
                            }
                        }
                    }

                    if (href && title && dateStr) {
                        results.push({ href, title, date: dateStr });
                    }
                });
                return results;
            }''')
        except Exception:
            return notices

        for item in items:
            title = clean_text(item.get("title", ""))
            href = item.get("href", "")
            date_str = item.get("date", "")

            # 跳过无效数据
            if not title or len(title) < 5:
                continue
            if not href or "javascript" in href.lower():
                continue
            if not date_str:
                continue

            # 构建完整 URL
            full_url = urljoin(self.BASE_URL, href)

            notices.append(Notice(
                site_id=self.SITE_ID,
                site_name=self.SITE_NAME,
                title=title[:200],
                date_str=date_str,
                url=full_url,
            ))

        return notices

    def _download_attachments(self, page, folder) -> List[str]:
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        """
        处理详情页：打开 URL → 提取整个页面文本 → AI 生成摘要
        """
        result = {"body": "", "attachments": [], "ai_summary": ""}

        if not url:
            return result

        page = self.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            self.wait_for_spa(page, 3)

            # 提取正文（基类统一实现）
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
                result["attachments"] = self._download_attachments(page, notice_folder)

            # 生成 AI 摘要
            if self.enable_ai_summary and (result["body"] or result["attachments"]):
                from utils.ai_summarizer import summarize_content
                from utils.notice_folder import save_ai_summary

                content = result["body"]
                if result["attachments"]:
                    from utils.ai_summarizer import read_file_content
                    for att in result["attachments"]:
                        att_content = read_file_content(att)
                        if att_content and not att_content.startswith("["):
                            content += f"\n\n=== 附件内容 ===\n{att_content}"

                if content:
                    result["ai_summary"] = summarize_content(content, title)
                    if notice_folder and result["ai_summary"] and not result["ai_summary"].startswith("["):
                        save_ai_summary(notice_folder, result["ai_summary"], title, date_str or "")

            page.close()
            return result

        except Exception as e:
            print(f"[Nmgpower fetch_detail_full 错误] {url}: {e}")
            return result
        finally:
            page.close()
