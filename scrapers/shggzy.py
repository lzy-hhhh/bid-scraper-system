"""
bid-scraper-system / scrapers / shggzy.py
上海公共资源交易平台爬虫
URL: https://www.shggzy.com/

结构分析：
- 首页有多个栏目：国企采购、建设工程、政府采购、机电设备 etc.
- 每个栏目有独立的招标公告列表页
- 列表页结构：ul.cs-news-list li，onclick 调用 window.open('/jyxxjdgg/{ID}?...')
- 标题：span.cs-span2
- 日期：最后一个 span，格式 YYYY-MM-DD
- 翻页：layui 分页，URL 格式：queryContents_N.jhtml?...
- 无需登录

抓取策略：
1. 从首页获取所有栏目 URL
2. 访问每个栏目的招标公告列表页
3. 提取公告信息
"""

from pathlib import Path
from typing import List
import re
import datetime

from . import BaseScraper, Notice, clean_text, urljoin
from playwright.sync_api import Page


class ShggzyScraper(BaseScraper):
    SITE_ID = "shggzy"
    SITE_NAME = "上海公共资源交易平台"
    BASE_URL = "https://www.shggzy.com"

    # 要抓取的栏目列表（href -> 栏目名）
    CATEGORIES = {
        "/gqcg": "国企采购",
        "/jyxxgc": "建设工程",
        "/jyxxzc": "政府采购",
        "/jyxxjd": "机电设备",
        "/jyxxtl": "交通系统",
        "/jyxxjs": "技术交易",
        "/jyxxtpf": "碳排交易",
        "/jyxxnc": "农村产权",
        "/jyxxpm": "拍卖服务",
        "/jyxxyp": "药械采购",
        "/jyxxwzcg": "综合采购",
        "/jyxxwtl": "体育资源",
        "/jyxxzl": "不动产租赁",
        "/tszc": "资产处置",
        "/zscq": "知识产权",
        "/jyxxlsjy": "粮食交易",
        "/jyxxny": "新能源汽车补助",
    }

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        """
        抓取所有栏目的招标公告（日期驱动）

        翻页逻辑：
        - 如果 target_date 为 None：每栏目翻前 3 页（默认今天 + 昨天）
        - 如果 target_date 有值：翻页直到最早日期 < target_date
        """
        all_notices = []

        # 确定目标日期
        if target_date:
            stop_date = target_date
        else:
            # 默认模式：使用昨天作为停止日期
            stop_date = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")

        page = self.new_page()

        for category_href, category_name in self.CATEGORIES.items():
            # 访问栏目页面
            category_url = urljoin(self.BASE_URL, category_href)
            try:
                page.goto(category_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                self.wait_for_spa(page, 3)

                # 点击"招标公告"子类别（如果存在）
                try:
                    page.click('text=招标公告', timeout=3000)
                    self.wait_for_spa(page, 3)
                except:
                    pass

                # 提取当前栏目的公告
                notices = self._extract(page, category_name)
                all_notices.extend(notices)

                # 翻页抓取更多
                pg = 2
                max_pages = 20  # 安全上限
                while pg <= max_pages:
                    next_url = category_url.replace(".jhtml", f"_{pg}.jhtml")
                    if ".jhtml" not in next_url:
                        next_url = category_url + f"_{pg}.jhtml"

                    page2 = self.new_page()
                    try:
                        page2.goto(next_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                        self.wait_for_spa(page2, 3)

                        notices2 = self._extract(page2, category_name)
                        if not notices2:
                            break

                        all_notices.extend(notices2)

                        # 检查最早日期
                        if notices2:
                            earliest = notices2[-1].date_str
                            if earliest < stop_date:
                                break

                        pg += 1
                    except:
                        break
                    finally:
                        page2.close()

            except Exception as e:
                print(f"  [Error] 栏目 {category_name}: {e}")
                continue

        page.close()
        return all_notices

    def _extract(self, page: Page, category_name: str = "") -> List[Notice]:
        """从列表页提取公告"""
        notices = []

        # 使用 JavaScript 获取所有 li 元素
        try:
            items = page.evaluate('''() => {
                const items = [];
                // 尝试多种选择器
                const selectors = [
                    "ul.cs-news-list li",
                    ".news-list li",
                    ".list-content li",
                    "li[onclick*='window.open']"
                ];

                for (const selector of selectors) {
                    document.querySelectorAll(selector).forEach(li => {
                        const onclick = li.getAttribute("onclick");
                        if (!onclick || !onclick.includes("window.open")) return;

                        // 提取 URL
                        const urlMatch = onclick.match(/window\\.open\\(['"]([^'"]+)['"]\\)/);
                        if (!urlMatch) return;

                        const span2 = li.querySelector(".cs-span2");
                        let title = span2 ? span2.innerText.trim() : "";
                        if (!title) {
                            title = li.innerText.trim().split('\\n')[0];
                        }
                        if (!title || !title.includes("公告")) return;

                        // 提取日期
                        const spans = li.querySelectorAll("span");
                        let dateStr = "";
                        for (let i = spans.length - 1; i >= 0; i--) {
                            const text = spans[i].innerText.trim();
                            const dateMatch = text.match(/(\\d{4}-\\d{2}-\\d{2})/);
                            if (dateMatch) {
                                dateStr = dateMatch[1];
                                break;
                            }
                        }
                        if (!dateStr) return;

                        items.push({
                            url: urlMatch[1],
                            title: title,
                            date: dateStr
                        });
                    });
                    if (items.length > 0) break;
                }
                return items;
            }''')
        except Exception as e:
            print(f"  [Error] 提取失败：{e}")
            return notices

        for item in items:
            title = clean_text(item["title"])
            # 移除编号等额外信息
            title = title.split('\n')[0].strip()

            if len(title) < 5:
                continue

            # 添加栏目前缀
            if category_name:
                title = f"[{category_name}] {title}"

            # 构建完整 URL
            full_url = urljoin(self.BASE_URL, item["url"])

            notices.append(Notice(
                site_id=self.SITE_ID,
                site_name=self.SITE_NAME,
                title=title[:200],
                date_str=item["date"],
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
            print(f"[Shggzy fetch_detail_full 错误] {url}: {e}")
            return result
        finally:
            page.close()
