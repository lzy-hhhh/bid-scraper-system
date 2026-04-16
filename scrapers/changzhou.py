"""
bid-scraper-system / scrapers / changzhou.py
常州市公共资源交易网爬虫
URL: http://ggzy.xzsp.changzhou.gov.cn/zbjh/lawInfo.html

结构分析（2026-04-12 实测）：
- 列表页：table tr，每条包含序号、标题、发布时间
- 标题链接：td 内的 a 标签，href 格式：/zbjh/YYYYMMDD/{uuid}.html
- 日期：第 3 列 td，格式 YYYY-MM-DD
- 翻页：下页按钮，URL 带 page 参数
- 无需登录
"""

from pathlib import Path
from typing import List
import re
import datetime

from . import BaseScraper, Notice, clean_text, urljoin
from playwright.sync_api import Page


class ChangzhouScraper(BaseScraper):
    SITE_ID = "changzhou"
    SITE_NAME = "常州公共资源交易网"
    BASE_URL = "http://ggzy.xzsp.changzhou.gov.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        """
        抓取列表页（日期驱动）

        翻页逻辑：
        - 如果 target_date 为 None：翻前 5 页（默认今天 + 昨天）
        - 如果 target_date 有值：翻页直到最早日期 < target_date
        """
        page = self.new_page()
        url = self.config["url"]

        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))

        notices = self._extract(page)

        # 确定翻页策略
        stop_date = target_date if target_date else (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")

        # 翻页抓取更多
        base_url = url
        pg = 2
        max_pages = 30
        while pg <= max_pages:
            next_url = f"{base_url}&page={pg}" if "page=" in base_url else f"{base_url}?page={pg}"
            if "?" in base_url and "page=" not in base_url:
                next_url = f"{base_url}&page={pg}"

            page2 = self.new_page()
            try:
                page2.goto(next_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                self.wait_for_spa(page2, 4)

                notices2 = self._extract(page2)
                if not notices2:
                    break

                notices.extend(notices2)

                # 检查这一页最早的日期（最后一条）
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

        # 使用 JavaScript 评估获取所有 tr 元素
        try:
            items = page.evaluate('''() => {
                const trs = document.querySelectorAll("table tr");
                const results = [];
                trs.forEach((tr, i) => {
                    if (i === 0) return; // 跳过表头
                    const a = tr.querySelector("a");
                    const tds = tr.querySelectorAll("td");
                    if (!a || tds.length < 2) return;

                    const href = a.getAttribute("href");
                    const title = a.innerText.trim();

                    // 日期可能在第 2 或第 3 列
                    let dateStr = "";
                    for (let i = 1; i < tds.length; i++) {
                        const tdText = tds[i].innerText.trim();
                        const dateMatch = tdText.match(/(\\d{4}-\\d{2}-\\d{2})/);
                        if (dateMatch) {
                            dateStr = dateMatch[1];
                            break;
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
            print(f"[Changzhou fetch_detail_full 错误] {url}: {e}")
            return result
        finally:
            page.close()
