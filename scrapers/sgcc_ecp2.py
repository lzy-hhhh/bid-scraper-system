"""
bid-scraper-system / scrapers / sgcc_ecp2.py
国家电网 ECP2.0 招标采购公告爬虫
列表 URL: https://ecp.sgcc.com.cn/ecp2.0/portal/#/list/list-com/2018032600000014_5_2018032700291334
详情 URL: https://ecp.sgcc.com.cn/ecp2.0/portal/#/doc/doci-bid/{noticeId}_{listId}

探测结论（2026-03-24）：
- SPA AngularJS，#hash 路由
- 列表页结构：table tbody tr，每行 2 个 td
  - td[0] = 公告标题（无 <a>，链接在 td 或 tr 级别）
  - td[1] = 日期 YYYY-MM-DD
- 标题格式：【单位名】标题正文
- 详情页包含正文 + 附件下载链接
- 无需登录
"""

import re
from pathlib import Path
from typing import List

from . import BaseScraper, Notice, clean_text
from playwright.sync_api import Page


class SgccECP2Scraper(BaseScraper):
    SITE_ID = "sgcc_ecp2"
    SITE_NAME = "国家电网 ECP2.0（招标采购公告）"
    BASE = "https://ecp.sgcc.com.cn/ecp2.0/portal/"
    LIST_HASH = "#/list/list-com/2018032600000014_5_2018032700291334"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        """
        抓取列表页（日期驱动）

        翻页逻辑：
        - 如果 target_date 为 None：翻前 3 页（默认今天 + 昨天）
        - 如果 target_date 有值：翻页直到最早日期 < target_date
        """
        page = self.new_page()
        page.goto(self.BASE + self.LIST_HASH, wait_until="domcontentloaded", timeout=self.timeout_ms)

        # 国网 ECP2.0 是 AngularJS SPA，静态等待最可靠
        wait_sec = self.config.get("wait_sec", 12)
        import time as _time
        _time.sleep(wait_sec)

        # 额外等表格出现
        try:
            page.wait_for_selector("table tbody tr", timeout=8000)
        except Exception:
            pass

        notices = self._extract(page)

        # 确定翻页策略
        if target_date:
            # 日期驱动：翻页直到最早日期 < target_date
            max_pages = 30
            pg = 2
            while pg <= max_pages:
                page2 = self.new_page()
                try:
                    pg_url = f"{self.BASE}{self.LIST_HASH}?pageNum={pg}"
                    page2.goto(pg_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                    _time.sleep(wait_sec - 3)
                    try:
                        page2.wait_for_selector("table tbody tr", timeout=6000)
                    except Exception:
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
            # 默认模式：翻前 3 页
            for pg in range(2, 4):
                page2 = self.new_page()
                try:
                    pg_url = f"{self.BASE}{self.LIST_HASH}?pageNum={pg}"
                    page2.goto(pg_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                    _time.sleep(wait_sec - 3)
                    try:
                        page2.wait_for_selector("table tbody tr", timeout=6000)
                    except Exception:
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
        rows = page.locator("table tbody tr")
        count = rows.count()

        for i in range(count):
            try:
                row = rows.nth(i)
                tds = row.locator("td")
                td_count = tds.count()

                # 跳过非数据行（表头/分隔行等通常有更多列或特殊文本）
                if td_count < 2:
                    continue

                # 取标题列 td[0]
                title_td = tds.nth(0)
                title_cell_text = clean_text(title_td.inner_text(timeout=2000))

                # 跳过表头/分隔行
                skip = ["上一页", "下一页", "首页", "末页", "操作", "共", "页", "编号", "勾选", "全选", "公告标题"]
                if any(s in title_cell_text for s in skip) or not title_cell_text.strip():
                    continue

                # 国家电网 ECP2.0 使用 AngularJS 组件绑定事件
                # 需要点击行来获取详情页 URL（会打开新标签页）
                href = ""
                try:
                    # 监听新页面事件
                    with self.ctx.expect_page(timeout=5000) as new_page_info:
                        row.click()
                    new_page = new_page_info.value
                    new_url = new_page.url

                    # 直接使用完整 URL（Angular hash 路由需要完整路径）
                    href = new_url

                    # 关闭新页面
                    new_page.close()
                except Exception as e:
                    # 点击失败时尝试其他方式
                    pass

                # 取日期列 td[1]
                date_str = ""
                try:
                    date_td = tds.nth(1)
                    date_text = clean_text(date_td.inner_text(timeout=1000))
                    dm = re.search(r"(\d{4}-\d{2}-\d{2})", date_text)
                    date_str = dm.group(1) if dm else ""
                except Exception:
                    pass

                if not title_cell_text or len(title_cell_text) < 5:
                    continue

                notices.append(Notice(
                    site_id=self.SITE_ID,
                    site_name=self.SITE_NAME,
                    title=title_cell_text[:200],
                    date_str=date_str,
                    url=href if href else "",  # href 已经是完整 URL
                ))
            except Exception:
                continue
        return notices

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        """
        处理详情页（SPA 点击型）：
        1. 打开列表页
        2. 点击对应列表项加载详情
        3. 提取整个页面文本（基类 _extract_body）
        4. AI 生成摘要
        """
        result = {"body": "", "attachments": [], "ai_summary": ""}

        # 从 URL 中提取 noticeId（SGCC 使用 hash 路由）
        notice_match = re.search(r"/doc/doci-bid/([^_]+)", url)
        if not notice_match:
            return result

        page = self.new_page()
        try:
            # 打开列表页
            list_url = self.BASE + self.LIST_HASH
            page.goto(list_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            self.wait_for_spa(page, 12)

            # 等待表格出现
            try:
                page.wait_for_selector("table tbody tr", timeout=8000)
            except:
                pass

            # 查找对应 noticeId 的行并点击
            js_find_and_click = f"""() => {{
                const rows = document.querySelectorAll("table tbody tr");
                for (let row of rows) {{
                    const tds = row.querySelectorAll("td");
                    if (tds.length >= 2) {{
                        const titleText = tds[0]?.innerText || "";
                        // 点击行触发详情页
                        row.click();
                        return true;
                    }}
                }}
                return false;
            }}"""

            # SGCC 是 SPA 点击型，需要找到对应的行
            # 简化处理：直接打开详情 URL（因为 URL 已经包含完整 hash 路由）
            page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            self.wait_for_spa(page, 6)

            # 提取正文（基类统一实现）
            result["body"] = self._extract_body(page)

            # 创建公告文件夹
            notice_folder = None
            if self.attachment_dir and title:
                from utils.notice_folder import get_notice_folder
                notice_folder = get_notice_folder(
                    self.attachment_dir, self.SITE_NAME, date_str or "", title
                )

            # 下载附件（SGCC 有自定义附件下载逻辑）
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
            print(f"[SGCC ECP2 fetch_detail_full 错误] {url}: {e}")
            return result
        finally:
            page.close()

    def _download_attachments(self, page: Page, folder: Path) -> List[str]:
        """
        国家电网 ECP2.0 的附件下载逻辑

        参数:
            page: 当前详情页
            folder: 公告文件夹路径

        返回:
            下载的文件路径列表
        """
        from utils.smart_attachment_finder import download_attachments

        downloaded, skipped = download_attachments(
            page,
            str(folder),
            base_url=self.BASE,
            max_files=5,
            verbose=True,
        )
        return downloaded
