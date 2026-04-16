"""
bid-scraper-system / scrapers / trade365.py
365 招标网（中招联合招标采购平台）招标公告爬虫
URL: http://www.365trade.com.cn/zbgg/index.jhtml

探测结论（2026-04-09 实测）：
- 结构：ul.searchList li，每条包含"类型 + 标题 + 发布日期：YYYY-MM-DD + 详情"
- 详情页链接在 li 内的 a 标签，href 格式：/zfwzb/xxx.jhtml 或 /zgczb/xxx.jhtml
- 翻页：index_N.jhtml?page=N（N=2,3...）
- 无需登录
- 注意：headless 模式下 locator 不可靠，需使用 page.evaluate() 提取元素
"""

from pathlib import Path
from typing import List

from . import BaseScraper, Notice, clean_text, urljoin
from playwright.sync_api import Page
import re


class Trade365Scraper(BaseScraper):
    SITE_ID = "trade365"
    SITE_NAME = "365 招标网"
    BASE_URL = "http://www.365trade.com.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        """
        抓取列表页（日期驱动）

        翻页逻辑：
        - 如果 target_date 为 None：翻前 10 页（默认今天 + 昨天）
        - 如果 target_date 有值：翻页直到最早日期 < target_date
        """
        page = self.new_page()
        url = self.config["url"]

        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 6))

        # 等待列表元素出现
        try:
            page.wait_for_selector("ul.searchList li", timeout=5000)
        except:
            pass

        notices = self._extract(page)

        # 确定翻页策略
        if target_date:
            # 日期驱动：翻页直到最早日期 < target_date
            base_url = url.replace("index.jhtml", "index_1.jhtml")
            max_pages = 50
            pg = 2
            while pg <= max_pages:
                next_url = f"{base_url.replace('_1.jhtml', f'_{pg}.jhtml')}"
                page2 = self.new_page()
                try:
                    page2.goto(next_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                    self.wait_for_spa(page2, 4)
                    try:
                        page2.wait_for_selector("ul.searchList li", timeout=5000)
                    except:
                        pass
                    notices2 = self._extract(page2)
                    if not notices2:
                        break

                    notices.extend(notices2)

                    # 检查这一页最早的日期（最后一条）
                    earliest_date = notices2[-1].date_str
                    if earliest_date < target_date:
                        break

                    pg += 1
                except Exception:
                    break
                finally:
                    page2.close()
        else:
            # 默认模式：翻前 10 页（覆盖更多数据）
            base_url = url.replace("index.jhtml", "index_1.jhtml")
            for pg in range(2, 11):
                next_url = f"{base_url.replace('_1.jhtml', f'_{pg}.jhtml')}"
                page2 = self.new_page()
                try:
                    page2.goto(next_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                    self.wait_for_spa(page2, 4)
                    try:
                        page2.wait_for_selector("ul.searchList li", timeout=5000)
                    except:
                        pass
                    notices2 = self._extract(page2)
                    if not notices2:
                        break
                    notices.extend(notices2)
                except Exception:
                    break
                finally:
                    page2.close()

        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        """从列表页提取公告"""
        notices = []

        # 使用 JavaScript 评估获取所有 li 元素（headless 模式下 locator 不可靠）
        try:
            items = page.evaluate('''() => {
                const lis = document.querySelectorAll("ul.searchList li");
                return Array.from(lis).map(li => {
                    const a = li.querySelector("a");
                    return {
                        text: li.innerText,
                        href: a ? a.getAttribute("href") : null
                    };
                });
            }''')
        except Exception:
            return notices

        for item in items:
            li_text = item.get("text", "")
            href = item.get("href", "")

            # 跳过不包含"发布日期"的元素（可能是分页导航）
            if "发布日期" not in li_text:
                continue

            # 提取日期
            date_match = re.search(r"发布日期.(\d{4}-\d{2}-\d{2})", li_text)
            if not date_match:
                continue
            date_str = date_match.group(1)

            # 跳过无效链接
            if not href or "javascript" in href.lower():
                continue

            # 提取标题（移除"详情"字样和类型前缀）
            title = clean_text(li_text)
            # 移除"发布日期：xxx"之后的内容
            title = re.split(r'\n*发布日期', title)[0].strip()
            # 移除" | 详情"等尾部内容
            title = re.sub(r'\s*\|\s*(详情 | 发布日期).*$', '', title)
            # 移除开头的类型（如"服务"、"货物"、"工程"）- 类型占一整行，后面是标题
            lines = title.split('\n')
            if lines and lines[0] in ['服务', '货物', '工程']:
                title = '\n'.join(lines[1:])
            title = title.strip()

            # 跳过太短或包含分页关键词的标题
            skip = ["上一页", "下一页", "首页", "末页", "共", "页"]
            if len(title) < 5 or any(s in title for s in skip):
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
            print(f"[Trade365 fetch_detail_full 错误] {url}: {e}")
            return result
        finally:
            page.close()

    def _download_attachments(self, page: Page, folder) -> List[str]:
        """下载附件：调用智能检测模块"""
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
