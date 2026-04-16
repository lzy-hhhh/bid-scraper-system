"""
bid-scraper-system / scrapers / cr95306.py
国铁采购平台 95306 招标公告爬虫
URL: https://cg.95306.cn/baseinfor/notice/toBuyNoticeMore?bidType=01&transactionType=01&navigation=c

探测结论（2026-04-09 实测）：
- 结构：div.text_row，每条包含"[项目公告] 标题"和"发布日期：YYYY-MM-DD"（分两行）
- 链接是 javascript:void(0)，onclick 调用 noticeDetail('noticeId')
- 详情页 URL: /baseinfor/notice/noticeDetail?noticeId={ID}
- 有翻页 pageNum=2, pageNum=3...（每页 10 条，共 10 页 +）
- 注意：部分详情页需要登录才能查看完整内容
- **滑块验证**：偶尔出现滑块验证，刷新页面 2-3 次后会自动消失

URL 参数说明：
- noticeType=01: 招标公告
- noticeType=02: 中标公告
- noticeType=03: 变更公告
- 不指定 noticeType 参数：显示所有类型公告（推荐，让 AI 在探索时自行判断）

注意事项：
- 用户可能只需要特定类型的公告（如项目公告、变更公告）
- 不要在 URL 中硬编码 noticeType，让 AI 在探索网页时根据公告标题/内容自行判断类型
- 关键词过滤应该在 AI 探索后进行，而不是在 URL 参数层面过滤
"""

from pathlib import Path
from typing import List
import datetime

from . import BaseScraper, Notice, clean_text, urljoin
from playwright.sync_api import Page
import re


class Cr95306Scraper(BaseScraper):
    SITE_ID = "cr95306"
    SITE_NAME = "国铁采购平台 95306"
    BASE = "https://cg.95306.cn"

    def _check_slider_captcha(self, page: Page) -> bool:
        """检查是否出现滑块验证"""
        captcha_indicators = [
            "captcha",
            "slider",
            "验证",
            "拖动",
            "拼图",
        ]
        try:
            body_text = page.locator("body").first.inner_text(timeout=2000).lower()
            return any(ind in body_text for ind in captcha_indicators)
        except Exception:
            return False

    def _goto_with_retry(self, page: Page, url: str, max_retries: int = 3) -> bool:
        """打开 URL，如果遇到滑块验证则刷新重试"""
        for attempt in range(max_retries):
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                self.wait_for_spa(page, self.config.get("wait_sec", 8))

                # 检查是否出现滑块验证
                if self._check_slider_captcha(page):
                    print(f"[Cr95306] 检测到滑块验证，第 {attempt + 1} 次刷新...")
                    page.reload(wait_until="domcontentloaded", timeout=self.timeout_ms)
                    self.wait_for_spa(page, 5)
                    continue

                return True
            except Exception as e:
                if attempt == max_retries - 1:
                    print(f"[Cr95306] 打开 URL 失败：{e}")
                    return False
                continue
        return False

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        """
        抓取列表页（日期驱动）

        翻页逻辑：
        - 如果 target_date 为 None：使用昨天作为目标日期
        - 翻页直到日期早于目标日期或没有新公告
        """
        page = self.new_page()
        url = self.config["url"]

        # 使用带重试的打开方式
        if not self._goto_with_retry(page, url):
            page.close()
            return []

        notices = self._extract(page)
        seen_ids = set(n.url.split("=")[-1] for n in notices)

        # 确定目标日期：如果没有指定，使用昨天
        if target_date is None:
            target_date = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")

        pg = 2
        max_pages = 30  # 安全上限
        while pg <= max_pages:
            next_url = f"{url}&pageNum={pg}"
            page2 = self.new_page()
            try:
                # 使用带重试的打开方式
                if not self._goto_with_retry(page2, next_url):
                    break

                notices2 = self._extract(page2)
                if not notices2:
                    break

                # 去重：只保留新的 noticeId
                new_notices = [n for n in notices2 if n.url.split("=")[-1] not in seen_ids]
                if not new_notices:
                    break  # 没有新公告，停止翻页

                # 先保存所有新公告
                for n in new_notices:
                    seen_ids.add(n.url.split("=")[-1])
                notices.extend(new_notices)

                # 检查这一页最早的公告日期（最后一条），如果早于目标日期则停止
                earliest_date = new_notices[-1].date_str
                if earliest_date < target_date:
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

        # 使用 div.text_row 选择器
        rows = page.locator("div.text_row")
        count = rows.count()

        for i in range(count):
            try:
                row = rows.nth(i)
                row_text = row.inner_text(timeout=2000)

                # 按换行符分割
                lines = row_text.split('\n')

                # 跳过不包含日期的行
                date_match = re.search(r"(\d{4}-\d{2}-\d{2})", row_text)
                if not date_match:
                    continue
                date_str = date_match.group(1)

                # 提取标题：第二行（索引 1），第一行是 [项目公告] 等状态
                title_line = lines[1].strip() if len(lines) > 1 else ""

                # 提取 onclick 中的 noticeId
                link = row.locator("a").first
                onclick = link.get_attribute("onclick", timeout=500) or ""
                id_match = re.search(r"noticeDetail\(['\"]([^'\"]+)['\"]\)", onclick)
                if not id_match:
                    continue
                notice_id = id_match.group(1)

                # 构建详情页 URL
                detail_url = f"{self.BASE}/baseinfor/notice/informationShow?id={notice_id}"

                # 跳过太短或包含分页关键词的标题
                skip = ["上一页", "下一页", "首页", "末页", "共", "页"]
                if len(title_line) < 5 or any(s in title_line for s in skip):
                    continue

                notices.append(Notice(
                    site_id=self.SITE_ID,
                    site_name=self.SITE_NAME,
                    title=title_line[:200],
                    date_str=date_str,
                    url=detail_url,
                ))
            except Exception:
                continue

        return notices

    def _download_attachments(self, page, folder) -> List[str]:
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE, max_files=5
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
            # 使用带重试的打开方式处理详情页
            if not self._goto_with_retry(page, url):
                page.close()
                return result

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
            print(f"[Cr95306 fetch_detail_full 错误] {url}: {e}")
            return result
        finally:
            if page.is_closed():
                page.close()
