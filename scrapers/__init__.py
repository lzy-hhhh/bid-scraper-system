"""
bid-scraper-system / scrapers/__init__.py
==========================================
爬虫基类：只定义接口和工具方法

架构原则：
1. 基类提供：工具方法 + 主流程框架 + 详情页统一处理
2. 子类实现：scrape_list() + fetch_detail_full()
"""

from __future__ import annotations
import re
import time
import datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Tuple
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright, Page, BrowserContext

# ============================================================
# 配置加载（统一从 config.config 导入，避免重复加载）
# ============================================================
from config.config import get_keywords, get_api_config


# ============================================================
# 数据结构
# ============================================================

@dataclass
class Notice:
    """单条招标公告"""
    site_id: str          # 站点标识
    site_name: str        # 站点名称
    title: str            # 标题
    date_str: str         # 日期字符串（如 "2026-03-24"）
    url: str              # 详情页 URL
    body: str = ""        # 正文（可能为空）
    body_preview: str = "" # 正文前 200 字预览
    attachments: List[str] = field(default_factory=list)  # 附件路径列表
    ai_summary: str = ""  # AI 生成的摘要

    def matches_keywords(self, keywords: List[str] = None) -> bool:
        """判断公告是否匹配关键词"""
        if not keywords:
            return True
        text = self.title + " " + (self.body or "") + " " + (self.ai_summary or "")
        for kw in keywords:
            if kw in text:
                return True
        return False

    def is_today_or_yesterday(self) -> bool:
        """判断是否今天或昨天的公告"""
        today = datetime.date.today()
        yesterday = today - datetime.timedelta(days=1)
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m-%d", "%Y年%m月%d日", "%Y.%m.%d"):
            try:
                parsed = datetime.datetime.strptime(self.date_str.strip(), fmt).date()
                return parsed in (today, yesterday)
            except ValueError:
                continue
        return False

    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================
# 工具函数
# ============================================================

def clean_text(text: str) -> str:
    """清理文本：去掉特殊空白字符"""
    if not text:
        return ""
    text = text.replace("\u3000", " ").replace("\xa0", " ").replace("\u00a0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join([line for line in lines if line])


def parse_date(text: str) -> str:
    """将各种日期格式标准化为 YYYY-MM-DD"""
    text = text.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日", "%Y.%m.%d", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    m = re.search(r"(\d{4})[-/年.](\d{1,2})[-/月.](\d{1,2})", text)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return text


def sanitize_filename(name: str) -> str:
    """文件名安全化"""
    return re.sub(r'[\\/:*?"<>|]', "_", name)[:80]


# ============================================================
# 基类
# ============================================================

class BaseScraper(ABC):
    """
    爬虫基类：只定义接口和工具方法

    子类必须实现：
      - scrape_list(): 抓取列表页
      - fetch_detail_full(): 处理详情页（正文 + 附件 + AI 摘要）

    基类提供：
      - 工具方法：new_page(), get_text(), get_href(), wait_for_spa()
      - 主流程：scrape() - 列表→过滤→详情
      - 默认实现：_extract_body() - 返回整个页面文本（AI 过滤噪音）
    """

    SITE_ID = "base"
    SITE_NAME = "基类"

    def __init__(self, config: dict, headless: bool = True, timeout_ms: int = 30000,
                 attachment_dir: str = "", enable_ai_summary: bool = False):
        self.config = config
        # 检查配置中是否有 headed 参数（覆盖 headless）
        if config.get("headed"):
            headless = False
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.attachment_dir = attachment_dir
        self.enable_ai_summary = enable_ai_summary
        self.ctx: Optional[BrowserContext] = None
        self.browser = None

    # ---- 生命周期 ----

    def launch(self):
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=self.headless)
        self.ctx = self.browser.new_context(locale="zh-CN", accept_downloads=True)

    def close(self):
        if self.ctx:
            self.ctx.close()
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()

    def __enter__(self):
        self.launch()
        return self

    def __exit__(self, *args):
        self.close()

    # ---- 工具方法（子类可选调用）----

    def new_page(self) -> Page:
        """创建新页面"""
        p = self.ctx.new_page()
        p.set_default_timeout(self.timeout_ms)
        return p

    def get_text(self, page: Page, selector: str, default: str = "") -> str:
        """按选择器提取文本"""
        try:
            return clean_text(page.locator(selector).first.inner_text(timeout=3000))
        except Exception:
            return default

    def get_href(self, page: Page, selector: str, base: str = "") -> str:
        """按选择器提取链接"""
        try:
            href = page.locator(selector).first.get_attribute("href", timeout=3000) or ""
            return urljoin(base, href) if base else href
        except Exception:
            return ""

    def wait_for_spa(self, page: Page, wait_sec: int = 5, selector: str = ""):
        """等待 SPA 动态内容加载"""
        if selector:
            try:
                page.wait_for_selector(selector, timeout=wait_sec * 1000)
                return
            except Exception:
                pass
        time.sleep(wait_sec)

    # ---- 主流程模板方法（子类不要覆盖）----

    def scrape(self, fetch_detail: bool = True, target_date: str = None) -> List[Notice]:
        """
        主入口：列表 → 过滤 → 详情

        参数:
          fetch_detail: 是否抓详情页（默认 True）
          target_date: 目标日期（格式 YYYY-MM-DD），None 则使用今天 + 昨天
        """
        keywords = get_keywords()

        # 计算目标日期
        if target_date:
            target_dates = [target_date]
        else:
            today = datetime.date.today().strftime("%Y-%m-%d")
            yesterday = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
            target_dates = [today, yesterday]

        with self:
            # 1. 抓列表
            notices = self.scrape_list(target_date=target_date)

            # 2. 过滤日期
            filtered = [n for n in notices if n.date_str in target_dates]

            # 3. 关键词过滤
            if keywords and filtered:
                before_kw = len(filtered)
                filtered = [n for n in filtered if n.matches_keywords(keywords)]
                if before_kw > len(filtered):
                    print(f"  [搜] 关键词过滤掉 {before_kw - len(filtered)} 条，剩余 {len(filtered)} 条")

            # 4. 去重
            if filtered:
                seen_titles = set()
                deduped = []
                for n in filtered:
                    norm = n.title.strip().lower()
                    if norm and norm not in seen_titles:
                        seen_titles.add(norm)
                        deduped.append(n)
                filtered = deduped

            # 5. 处理详情
            if fetch_detail and filtered:
                filtered = self._process_details_serial(filtered)

            return filtered

    def _process_details_serial(self, notices: List[Notice]) -> List[Notice]:
        """串行处理所有公告详情"""
        if not notices:
            return notices

        print(f"  [文] 开始处理 {len(notices)} 条详情...")

        for i, notice in enumerate(notices):
            try:
                detail = self.fetch_detail_full(notice.url, notice.title, notice.date_str)
                notice.body = detail.get("body", "")
                notice.attachments = detail.get("attachments", [])
                notice.ai_summary = detail.get("ai_summary", "")
                notice.body_preview = notice.body[:300] if notice.body else ""

                if (i + 1) % 5 == 0 or i == len(notices) - 1:
                    print(f"  [文] 已处理 {i + 1}/{len(notices)} 条详情")
            except Exception as e:
                print(f"  [详情处理错误] {notice.url}: {e}")

        return notices

    # ---- 子类必须实现的方法 ----

    @abstractmethod
    def scrape_list(self, target_date: str = None) -> List[Notice]:
        """
        子类必须实现：抓取列表页

        参数:
          target_date: 目标日期（格式 YYYY-MM-DD），None 表示不限制

        返回:
          List[Notice] - 公告列表
        """
        raise NotImplementedError

    def fetch_detail_full(self, url: str, title: str = "", date_str: str = "") -> dict:
        """
        子类必须实现：处理详情页

        参数:
          url: 详情页 URL
          title: 公告标题
          date_str: 公告日期

        返回:
          {
              "body": "正文内容",
              "attachments": ["/path/to/file.pdf", ...],
              "ai_summary": "AI 生成的摘要"
          }

        注意:
          如果网站没有实际详情页（如列表页即完整信息），返回空 dict 即可
        """
        raise NotImplementedError

    # ---- 默认实现（子类可选覆盖）----

    def _extract_body(self, page: Page) -> str:
        """
        提取正文（默认实现：返回整个页面文本）

        子类可以覆盖此方法，使用特定选择器提取正文
        """
        try:
            full_text = page.evaluate("() => document.body.innerText")
            return full_text[:5000]
        except Exception:
            return ""

    def _download_attachments(self, page: Page, folder: Path) -> List[str]:
        """
        下载附件（默认实现：返回空列表）

        子类可以覆盖此方法，实现具体下载逻辑
        """
        return []
