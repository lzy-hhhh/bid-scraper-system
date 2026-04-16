"""
bid-scraper-system / utils / smart_attachment_finder.py
=========================================================
智能附件发现模块 - 混合方法：关键词匹配 + 行为验证

优化点：
1. 扩展关键词匹配（不依赖死约束）
2. 智能去重（相同文件名只保留一个）
3. 支持多种扩展名
"""

import os
import re
import time
import requests
from typing import List, Optional, Tuple, Set
from urllib.parse import urljoin, urlparse, unquote
from pathlib import Path

from playwright.sync_api import Page


# ============================================================
# 支持的附件扩展名
# ============================================================
SUPPORTED_EXTENSIONS = [
    # 文档类
    ".pdf", ".doc", ".docx", ".wps",
    ".xls", ".xlsx", ".et",
    ".ppt", ".pptx", ".dps",
    ".txt", ".rtf",
    # 压缩包
    ".zip", ".rar", ".7z", ".tar", ".gz",
    # 图片
    ".jpg", ".jpeg", ".png", ".gif",
]

# 需要登录才能下载的按钮关键词
LOGIN_REQUIRED_KEYWORDS = [
    "获取招标文件", "获取采购文件", "获取竞谈文件", "获取磋商文件",
    "获取询价文件", "获取预审文件", "获取资格预审",
    "付费下载", "报名下载", "登录后查看", "登录后下载",
    "购买招标文件", "购买采购文件", "申请下载", "确认下载",
]

# 公开下载按钮关键词（宽松匹配）
PUBLIC_DOWNLOAD_KEYWORDS = [
    # 公告类
    "公告", "公示", "通知", "通告",
    # 下载类
    "下载", "查看", "获取",
    # 文件类型暗示
    "文件", "文档", "资料", "附件",
]

# 快速排除的按钮文本
SKIP_BUTTON_KEYWORDS = [
    "打印", "分享", "收藏", "举报", "投诉", "咨询",
    "返回", "关闭", "取消", "上一页", "下一页",
    "首页", "末页", "刷新",
]


class AttachmentInfo:
    """附件信息结构"""
    def __init__(self, name: str, url: str, needs_login: bool = False, is_button: bool = False):
        self.name = name
        self.url = url
        self.needs_login = needs_login
        self.is_button = is_button


class AttachmentExplorer:
    """智能附件探索器"""

    def __init__(self, page: Page, base_url: str = "", verbose: bool = True):
        self.page = page
        self.base_url = base_url
        self.verbose = verbose
        self.seen_names: Set[str] = set()  # 文件名去重

    def log(self, msg: str):
        if self.verbose:
            msg = msg.encode('gbk', errors='replace').decode('gbk')
            print(f"  {msg}")

    def explore(self) -> List[AttachmentInfo]:
        """探索页面，返回所有附件信息"""
        try:
            current_url = self.page.url
            self.log(f"[Explore] Current URL: {current_url}")
        except Exception:
            pass

        self.log("[Explore] Scanning page for attachments...")
        attachments = []

        # 策略 1：查找直接的文件链接（href 包含扩展名）
        direct_downloads = self._find_direct_downloads()
        attachments.extend(direct_downloads)

        # 策略 2：查找按钮式下载（关键词匹配）
        button_downloads = self._find_button_downloads()
        attachments.extend(button_downloads)

        # 去重
        unique = self._deduplicate(attachments)

        direct_count = sum(1 for a in unique if not a.needs_login and not a.is_button)
        button_count = sum(1 for a in unique if a.is_button and not a.needs_login)
        login_count = sum(1 for a in unique if a.needs_login)

        self.log(f"[Explore] Found {len(unique)} unique items: {direct_count} direct, {button_count} button, {login_count} need login")
        return unique

    def _find_direct_downloads(self) -> List[AttachmentInfo]:
        """查找直接可下载的文件链接"""
        self.log("  -> Scanning direct download links...")
        attachments = []

        # 策略 1: 查找 href 包含扩展名的链接
        for ext in SUPPORTED_EXTENSIONS:
            selector = f"a[href*='{ext}'], a[href$='{ext}']"
            try:
                links = self.page.locator(selector)
                count = links.count()
                for i in range(count):
                    link = links.nth(i)
                    href = link.get_attribute("href", timeout=500) or ""
                    if href and not href.startswith("javascript:"):
                        full_url = urljoin(self.base_url, href)
                        text = link.inner_text(timeout=500).strip() or ""
                        name = text if len(text) >= 3 else self._extract_filename(full_url)

                        # 去重检查
                        if self._is_duplicate(name):
                            continue

                        # 验证文件名是否以支持的扩展名结尾（排除 URL 参数中的假匹配）
                        name_lower = name.lower()
                        if not any(name_lower.endswith(ext.lower()) for ext in SUPPORTED_EXTENSIONS):
                            self.log(f"     Skip (invalid ext): {name[:50]}")
                            continue

                        attachments.append(AttachmentInfo(
                            name=name,
                            url=full_url,
                            needs_login=False,
                            is_button=False,
                        ))
                        self.log(f"     Found direct: {name[:50]}")
            except Exception:
                continue

        # 策略 2: 查找链接文本包含扩展名但 href 不包含的（如动态下载 URL）
        # 例如：上海公共资源：文本是"xxx.docx"，href 是"download.action?id=xxx"
        self.log("  -> Scanning links by text content...")
        try:
            all_links = self.page.locator("a[href]")
            count = all_links.count()
            for i in range(count):
                link = all_links.nth(i)
                text = link.inner_text(timeout=500).strip()

                # 检查文本是否以支持的扩展名结尾
                if not text:
                    continue

                text_lower = text.lower()
                has_ext = False
                for ext in SUPPORTED_EXTENSIONS:
                    if text_lower.endswith(ext):
                        has_ext = True
                        break

                if not has_ext:
                    continue

                # 检查 href 是否已经是直接文件链接（已处理过）
                href = link.get_attribute("href", timeout=500) or ""
                if not href or href.startswith("javascript:"):
                    continue

                # 跳过 href 已经包含扩展名的（策略 1 已处理）
                href_lower = href.lower()
                if any(href_lower.endswith(ext) or ext in href_lower for ext in SUPPORTED_EXTENSIONS):
                    continue

                # 这是一个文本含扩展名但 href 是动态 URL 的链接
                full_url = urljoin(self.base_url, href)
                name = text if len(text) >= 3 else self._extract_filename(full_url)

                # 去重检查
                if self._is_duplicate(name):
                    continue

                # 再次验证文件名
                name_lower = name.lower()
                if not any(name_lower.endswith(ext) for ext in SUPPORTED_EXTENSIONS):
                    continue

                attachments.append(AttachmentInfo(
                    name=name,
                    url=full_url,
                    needs_login=False,
                    is_button=False,
                ))
                self.log(f"     Found by text: {name[:50]}")
        except Exception:
            pass

        return attachments

    def _find_button_downloads(self) -> List[AttachmentInfo]:
        """
        查找按钮式下载链接

        判断逻辑：
        1. 按钮文本包含 LOGIN_REQUIRED_KEYWORDS → 需要登录
        2. 按钮文本包含 PUBLIC_DOWNLOAD_KEYWORDS + 扩展名 → 公开下载
        3. 按钮文本以扩展名结尾 → 公开下载
        """
        self.log("  -> Scanning button-style downloads...")
        attachments = []

        patterns = [
            "a[href*='javascript:void(0)']",
            "a[href='javascript:void(0)']",
            "a[onclick*='download']",
            "a[onclick*='Download']",
        ]

        for pattern in patterns:
            try:
                links = self.page.locator(pattern)
                count = links.count()
                if count > 0:
                    self.log(f"     Pattern '{pattern}' found {count} links")

                for i in range(count):
                    link = links.nth(i)
                    text = link.inner_text(timeout=1000).strip()

                    # 跳过空文本或太短的文本
                    if not text or len(text) < 2:
                        continue

                    # 跳过明显的非下载按钮
                    if any(kw in text for kw in SKIP_BUTTON_KEYWORDS):
                        continue

                    # 优先级 1: 检查是否需要登录
                    if any(kw in text for kw in LOGIN_REQUIRED_KEYWORDS):
                        self.log(f"     Skip (need login): {text[:50]}")
                        continue

                    # 优先级 2: 检查是否是公开下载
                    is_public = False

                    # 规则 A: 包含公开关键词 AND 包含扩展名关键词
                    has_public_kw = any(kw in text for kw in PUBLIC_DOWNLOAD_KEYWORDS)
                    has_ext = any(ext.lower() in text.lower() for ext in SUPPORTED_EXTENSIONS)

                    if has_public_kw and has_ext:
                        is_public = True
                        self.log(f"     Found public (kw+ext): {text[:50]}")
                    elif has_ext:
                        # 规则 B: 只要有扩展名（如"xxx.pdf"）
                        is_public = True
                        self.log(f"     Found public (has ext): {text[:50]}")
                    elif has_public_kw and len(text) > 4:
                        # 规则 C: 有关键词且长度合理（避免误匹配）
                        is_public = True
                        self.log(f"     Found public (kw match): {text[:50]}")

                    if is_public:
                        # 去重检查
                        if self._is_duplicate(text):
                            continue

                        attachments.append(AttachmentInfo(
                            name=text,
                            url=f"#public-button#{text}",
                            needs_login=False,
                            is_button=True,
                        ))
                        continue

                    # 不匹配任何规则，跳过
                    # self.log(f"     Skip (no match): {text[:50]}")

            except Exception as e:
                self.log(f"     Error: {e}")

        return attachments

    def _is_duplicate(self, name: str) -> bool:
        """检查是否重复（基于文件名）"""
        if not name:
            return True

        # 提取文件名（去除路径）
        name_key = self._extract_filename(name) if '/' in name or '\\' in name else name

        # 清理并标准化
        name_key = re.sub(r'[_\d]{10,}', '', name_key)  # 移除时间戳
        name_key = name_key.lower().strip()

        # 提取核心名称（移除扩展名）
        name_core = os.path.splitext(name_key)[0] if '.' in name_key else name_key

        if name_core in self.seen_names:
            return True

        self.seen_names.add(name_core)
        return False

    def _deduplicate(self, attachments: List[AttachmentInfo]) -> List[AttachmentInfo]:
        """去重：基于文件名"""
        seen: Set[str] = set()
        unique = []

        for att in attachments:
            # 提取文件名：优先使用 att.name（如果包含扩展名），否则从 URL 提取
            name_key = None

            # 检查 name 是否包含扩展名（如"招标公告.pdf"）
            if att.name and any(att.name.lower().endswith(ext) for ext in SUPPORTED_EXTENSIONS):
                name_key = self._extract_filename(att.name)
            elif att.url.startswith("#"):
                name_key = self._extract_filename(att.name)
            else:
                name_key = self._extract_filename(att.url)

            # 标准化
            name_core = os.path.splitext(name_key.lower())[0] if '.' in name_key else name_key.lower()
            name_core = re.sub(r'[_\d]{10,}', '', name_core)  # 移除时间戳

            if name_core in seen:
                continue

            seen.add(name_core)
            unique.append(att)

        return unique

    def _extract_filename(self, url_or_name: str) -> str:
        """从 URL 或文本提取文件名"""
        if not url_or_name or url_or_name.startswith("#"):
            return url_or_name

        # 如果是 URL
        if url_or_name.startswith("http"):
            parsed = urlparse(url_or_name)
            path = unquote(parsed.path)
            name = os.path.basename(path)
            return name if name else "attachment"

        # 如果是按钮文本，清理并返回
        return url_or_name.strip()


def click_and_download(page: Page, button_text: str, save_dir: str) -> Optional[str]:
    """
    点击按钮并等待下载，保存文件

    关键：使用 nth 索引选择器，避免 text 选择器的编码问题
    """
    save_path = Path(save_dir)
    save_path.mkdir(parents=True, exist_ok=True)

    try:
        # 策略 1：先找到所有 javascript:void(0) 按钮，然后匹配文本
        all_buttons = page.locator("a[href*='javascript:void(0)']")
        count = all_buttons.count()

        btn = None
        for i in range(count):
            try:
                candidate = all_buttons.nth(i)
                candidate_text = candidate.inner_text(timeout=500).strip()
                # 精确匹配或包含匹配
                if candidate_text == button_text or button_text in candidate_text:
                    if candidate.is_visible(timeout=500) and candidate.is_enabled(timeout=500):
                        btn = candidate
                        break
            except:
                continue

        if not btn:
            print(f"    Button not found: {button_text[:50]}")
            return None

        # 尝试多次等待下载，因为有些按钮点击后下载不是立即触发
        download = None
        for attempt in range(3):
            try:
                with page.expect_download(timeout=5000) as download_info:
                    btn.click()
                download = download_info.value
                break
            except Exception as e:
                # 如果没有触发下载，继续等待
                if attempt < 2:
                    import time
                    time.sleep(2)
                else:
                    raise

        if not download:
            return None

        filename = download.suggested_filename

        file_path = save_path / filename
        if file_path.exists():
            stem = file_path.stem
            suffix = file_path.suffix
            filename = f"{stem}_{int(time.time())}{suffix}"
            file_path = save_path / filename

        download.save_as(str(file_path))
        print(f"    Saved: {file_path}")
        return str(file_path)

    except Exception as e:
        print(f"    Download failed: {e}")
        return None


def download_file(url: str, save_dir: str, filename: str = "", timeout: int = 60) -> Optional[str]:
    """通过 requests 下载文件"""
    save_path = Path(save_dir)
    save_path.mkdir(parents=True, exist_ok=True)

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "*/*",
        }

        response = requests.get(url, headers=headers, timeout=timeout, stream=True, allow_redirects=True)
        response.raise_for_status()

        if not filename:
            content_disp = response.headers.get("Content-Disposition", "")
            if "filename=" in content_disp:
                filename = content_disp.split("filename=")[1].strip('"')
            else:
                parsed = urlparse(url)
                filename = unquote(os.path.basename(parsed.path))
                if not filename or "." not in filename:
                    filename = "attachment.pdf"

        file_path = save_path / filename
        if file_path.exists():
            stem = file_path.stem
            suffix = file_path.suffix
            filename = f"{stem}_{int(time.time())}{suffix}"
            file_path = save_path / filename

        with open(file_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        return str(file_path)

    except Exception as e:
        print(f"  [Download failed] {url}: {e}")
        return None


def download_attachments(
    page: Page,
    save_dir: str,
    base_url: str = "",
    max_files: int = 5,
    verbose: bool = True,
) -> Tuple[List[str], List[str]]:
    """
    探索页面并下载附件

    关键改进：
    - 对于按钮下载，每次点击后都重新加载页面以恢复状态
    - 先处理直接下载，再处理按钮下载
    """
    explorer = AttachmentExplorer(page, base_url, verbose)
    attachments = explorer.explore()

    downloaded = []
    skipped = []

    # 分离直接下载和按钮下载
    direct_downloads = [att for att in attachments if not att.is_button and not att.needs_login]
    button_downloads = [att for att in attachments if att.is_button and not att.needs_login]
    login_required = [att for att in attachments if att.needs_login]

    # 先处理直接下载
    for att in direct_downloads:
        if len(downloaded) >= max_files:
            break
        print(f"  [Download] {att.name[:50]}")
        file_path = download_file(att.url, save_dir, att.name)
        if file_path:
            downloaded.append(file_path)

    # 处理按钮下载 - 每次点击后重新加载页面
    original_url = page.url
    for att in button_downloads:
        if len(downloaded) >= max_files:
            break

        print(f"  [Click Button] {att.name[:50]}")

        file_path = click_and_download(page, att.name, save_dir)
        if file_path:
            downloaded.append(file_path)
        else:
            skipped.append(f"[Button failed] {att.name}")

        # 如果页面 URL 发生变化或下载失败，重新加载页面以恢复状态
        if page.url != original_url:
            print(f"    页面发生变化，重新加载...")
            try:
                page.goto(original_url, wait_until="domcontentloaded", timeout=10000)
                # 等待页面稳定
                import time
                time.sleep(5)
            except Exception as e:
                print(f"    重新加载失败：{e}")

    # 记录需要登录的附件
    for att in login_required:
        skipped.append(f"[Need login] {att.name}")

    if skipped:
        print(f"  [Skipped] {len(skipped)} items")

    return downloaded, skipped
