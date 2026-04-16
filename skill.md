---
name: bid-scraper-system
description: 多站招标公告日报系统。并行抓取多个招标平台，下载附件并生成 AI 摘要，按公告分文件夹存储，支持邮件通知。
---

# bid-scraper-system · 多站招标公告日报

## 快速开始

```bash
# 爬取所有站点（今天 + 昨天）
python master.py

# 爬取指定站点
python master.py --sites sgcc_ecp2 trade365

# 爬取指定日期
python master.py --date 2026-04-08

# 每个站点不同日期
python master.py --site-dates '{"sgcc_ecp2":"2026-04-08","trade365":"2026-04-07"}'
```

## 核心流程

```
用户请求 → 检查 attachments/缓存 → 有数据则读取 / 无数据则爬取 → 生成 HTML 报告 → 邮件发送
```

**大模型调用指南**：
1. 检查 `attachments/{站点名}/` 下是否有对应日期文件夹
2. 有数据 → 直接读取；无数据 → 调用 `master.py` 爬取
3. 读取 AI 摘要：`cat "attachments/{站点}/{日期}_{标题}/AI 摘要.txt"`

## 目录结构

```
bid-scraper-system/
├── master.py                    # 总调度器（并发控制、报告生成、邮件发送）
├── config/
│   ├── config.py                # 站点注册表 (SITE_REGISTRY) + 全局配置
│   └── settings.json            # 关键词配置 + AI API 配置
├── scrapers/
│   ├── __init__.py              # 基类 BaseScraper + Notice 数据类 + 工具函数
│   ├── registry.py              # 爬虫注册表映射 (site_id → Scraper 类)
│   └── {site}.py                # 各站点爬虫实现
├── utils/
│   ├── ai_summarizer.py         # AI 摘要生成 (千问 API，支持重试)
│   ├── notice_folder.py         # 公告文件夹管理
│   └── smart_attachment_finder.py  # 智能附件检测与下载
├── attachments/                 # 附件存储 (按站点/日期/标题 分组)
└── reports/                     # HTML 报告输出
```

> ⚠️ **注意**：如果爬虫返回 0 条数据，先检查 `config["url"]` 是否是**实际的列表页 URL**（很多网站首页不是公告页）！

## 参数说明

| 参数 | 默认 | 说明 |
|------|------|------|
| `--sites` | 全部 | 站点 ID 列表，如 `sgcc_ecp2 trade365` |
| `--date` | 今天 + 昨天 | 目标日期（格式 YYYY-MM-DD） |
| `--site-dates` | None | 每站点单独日期 `{"sgcc":"2026-04-08"}` |
| `--output` | 自动生成 | HTML 报告保存路径 |
| `--no-email` | False | 跳过邮件发送 |
| `--headed` | False | 显示浏览器窗口（调试用） |
| `--no-ai` | False | 禁用 AI 摘要 |
| `--no-parallel` | False | 串行执行（调试用） |
| `--workers` | 3 | 并行进程数 |
| `--timeout-ms` | 40000 | 页面加载超时（毫秒） |
| `--wait-sec` | 8 | SPA 等待时间（秒） |

## 附件存储结构

```
attachments/
├── 国家电网 ECP2.0/
│   └── 2026-04-09_某项目招标公告/
│       ├── 招标公告.pdf
│       ├── 附件 1.xlsx
│       └── AI 摘要.txt
└── 365 招标网/
    └── 2026-04-09_某服务项目/
        └── AI 摘要.txt
```

---

## 新站点接入流程

### ⚠️ 核心原则

**必须使用 `playwright-cli` 探索网站结构，禁止直接编写 Python 脚本！**

```bash
# 1. 打开网页验证 URL
playwright-cli open "URL" --headed

# 2. 检查列表页是否有数据
playwright-cli eval "() => document.querySelectorAll('table tr, li, .item').length"
# → 输出 0 = URL 错误或选择器不匹配

# 3. 分析详情页结构
playwright-cli eval "document.querySelector('a').click()"
playwright-cli snapshot
```

---

### 步骤

**1. 探索结构**：用 `playwright-cli` 分析列表页/详情页的选择器、日期格式、附件位置

**2. 创建爬虫**：参考 `scrapers/trade365.py`（JS 评估型）或 `scrapers/cr95306.py`（onclick 型）

**3. 注册站点**：
- 更新 `scrapers/registry.py`：导入并注册 Scraper 类
- 更新 `config/config.py`：添加 SITE_REGISTRY 条目

**4. 测试**：
```bash
# 单站点测试
python master.py --sites {site_id} --no-email --headed
```

---

### 关键提示

| 场景 | 解决方案 |
|------|----------|
| 多栏目网站 | 定义 `CATEGORIES` 字典，遍历所有栏目（参考 `scrapers/shggzy.py`） |
| 偶尔有附件 | 覆盖 `_download_attachments()` 调用智能检测（参考 `scrapers/changzhou.py`） |
| URL 参数决定类型 | 不要硬编码过滤参数，让 AI 探索时判断（见下方"URL 参数设计"） |
| 需要登录 | 设置 `login_required: True`，标记后 crawler 会跳过或提示 |

---

## 配置管理

### settings.json 结构

```json
{
  "keywords": ["基建", "技改", "检修", "施工"],
  "output_dir": "C:/Users/xxx/bid-scraper-system/reports",
  "api_config": {
    "api_key": "sk-xxx",
    "api_base": "https://coding.dashscope.aliyuncs.com/v1",
    "model": "qwen3-coder-next",
    "timeout_sec": 120,
    "max_retries": 2
  }
}
```

> ⚠️ **重要**：
> - API Key 不要提交到版本控制
> - 可使用环境变量覆盖：`export DASHSCOPE_API_KEY=xxx`

---

## 参考实现

| 文件 | 类型 | 特点 |
|------|------|------|
| `trade365.py` | JS 评估型 | 使用 `page.evaluate()` 提取数据 |
| `cr95306.py` | onclick 型 | 从 `onclick` 提取 ID 构造 URL |
| `sgcc_ecp2.py` | SPA 点击型 | 带完整附件下载功能 |
| `sinopec.py` | 伪协议型 | 处理 `javascript:toGetContent()` |
| `chdtp.py` | 传统 href 型 | 标准链接解析 |
| `cuecp.py` | SPA 点击型 | Vue Router 控制，URL 不变 |
| `shggzy.py` | 多栏目遍历型 | 遍历 17 个分栏目，带附件下载 |
| `huaian.py` | 直接链接型 | 附件为直接下载链接 |
| `changzhou.py` | 偶尔有附件 | 覆盖 `_download_attachments()` 调用智能检测 |
| `utils/smart_attachment_finder.py` | 通用模块 | 智能附件检测与下载 |

---

---

## 各站点特殊注意事项

| 站点 | 注意事项 |
|------|----------|
| 365 招标网 | 标题提取时必须先移除类型前缀（服务/货物/工程），否则关键词过滤会误匹配。标题格式：`类型\n标题\n发布日期：YYYY-MM-DD`，需用 split 移除第一行 |
| 国家电网 ECP2.0 | ①AI 摘要生成失败时，检查：enable_ai_summary=True、body 是否非空、附件读取是否成功；②**多个下载按钮时，第一个按钮可能不触发下载**（如"招标公告及投标邀请函"），代码会自动跳过并尝试下一个按钮；③按钮点击后页面状态会变化，每次按钮下载后会自动重新加载页面 |
| 上海公共资源 | 必须遍历所有 17 个分栏目（CATEGORIES 字典），附件链接为**动态下载 URL 型**（见下方"附件链接三种模式"） |
| 内蒙古电力/常州 | 偶尔有附件，必须覆盖 `_download_attachments()` 调用智能检测，不能依赖基类默认实现 |
| 国铁采购平台 | URL 参数 noticeType 决定公告类型（01=招标，02=中标），但建议不硬编码，让 AI 自行判断 |
| 淮安市公共资源 | 附件链接为**动态下载 URL 型**，链接文本含`.pdf`但 href 是 action URL |
| 南方电网 (csg) | 传统 HTML 页面，非 SPA。列表在第二个 `ul` 中，每条含 3 个链接（类型、公司、标题），标题链接格式`/zbgg/{ID}.jhtml`。详情页直接提取 body 文本即可 |
| 兴力 (xlzb) | **需要导航点击**：先访问首页，然后点击"业务公告"才能看到列表。列表在 iframe 中，标题链接格式`index_otherDetail.jsp?id=XXX`，日期在同行的 img 后。详情页也在 iframe 中 |
| 国网 ECP (sgcc_etp) | **SPA 需要长等待**：页面加载后需要等待 10 秒左右数据才会出来。列表在 table 中，标题链接格式`#/doc/doci-bid/ID/old`。详情页有"下载公告文件"按钮 |
| 优质采 (youzhicai) | **需要 headed 模式**：headless 模式下数据不加载，必须使用 `headless=False` 或在 `launch()` 中强制使用 headed 模式。列表在 `.project-li`，标题在 `.project-name0 a`，日期在 `.pub-value0`。URL 格式 `/nd/{ID}.html`。详情页需要 `wait_until="networkidle"` 确保数据加载完成 |
| 比地招标网 (bidizhaobiao) | **需要 headed 模式**：headless 模式下数据不加载。列表在 `.list-item`，标题在 `h4 a`，日期在第二个 `.info-item`。URL 格式 `info-{ID}.html`。每个 list-item 包含 2 个 info-item（第一个是地区，第二个是日期） |
| 中国能源建设 (ceec) | 传统 HTML 页面，列表在 `tr` 中，标题在 `a[href*="Detail.aspx"]`，日期在第二个 `td`。URL 格式 `YuGao_Detail.aspx?threadID=xxx`。标题包含类型前缀（服务类/货物类），需要移除 |
| 上海地铁采购 (dlzb) | 列表页提取数据，每条公告无单独日期，使用页面顶部的"更新时间"作为统一日期。标题可能重复两次，需去重。URL 格式 `d-zb-{ID}.html` |
| 中国电信阳光采购 (chinatelecom) | **前端路由型**：点击后 URL 不变，详情页无法直接访问。列表在第二个 table 中，每行 4 列（标题、起始时间、截止时间、发布日期）。提取列表页数据即可，正文为空时基于标题和日期生成简单摘要 |
| 金地集团 (gemdale) | **文本解析型**：数据在 body text 中，用换行分隔。格式为"日 + 年月 + 标题 + 截止日期"。需解析文本提取，详情页可能需要登录。标题需包含"招标"、"工程"或"合同"关键词 |
| 越秀地产 (yuexiu) | 传统 HTML 页面，列表在 `table tr` 中，标题在 `a` 链接中，日期在第二个 `td`。URL 格式 `/yuexiu/bid-notice/detail?post_id=xxx&bid_id=xxx`。详情页包含完整招标公告，正文提取使用 ref 选择器 |
| 苏电产业 (cyzb) | **文本解析型**：数据在 body text 中，每条公告包含标题、发布单位、日期。使用关键词匹配（公告/招标/通知/公示）提取，详情页使用前端路由。URL 格式 `#/notice/list?id=2` |
| 中国招标与采购网 (zbytb) | **搜索型平台**：需要关键词搜索才能获取公告列表，URL 格式 `https://www.zbytb.com/search/?key=关键词`。数据格式为"MM-DD + 标题"，详情页 URL 格式 `s-zb-{ID}.html`。标题需包含"公告"、"招标"、"采购"或"磋商"关键词 |
| 上海宝华 (baohuabidding) | **文本解析型**：数据在 body text 中，标题与日期 (YYYY-MM-DD) 交替出现。详情页可能需要登录，变更公告在标题中含"[变更公告]"需跳过 |
| 中广核 (cgnpc) | **列表页无日期**：列表页只显示标题和招标编号，日期需要在详情页提取。代码应先在列表页提取标题，详情页中用正则 `(\d{4}-\d{2}-\d{2})` 从正文提取日期 |

---

## 通用经验：列表页无日期时的处理

某些网站的列表页不显示每条公告的发布日期，只有进入详情页后才能看到日期。

**处理策略**：
1. 列表页提取时 `date_str` 设为空字符串
2. 详情页用正则从正文提取日期：`re.search(r"(\d{4}-\d{2}-\d{2})", body)`
3. 创建公告文件夹时使用详情页提取的日期

**代码模板**：
```python
# 列表页提取
notices.append(Notice(
    site_id=self.SITE_ID,
    title=title,
    date_str="",  # 列表页无日期，留空
    url=full_url,
))

# 详情页提取日期
def fetch_detail_full(self, url, title="", date_str=""):
    result = {"body": "", "attachments": []}
    # ... 打开页面提取正文 ...
    
    # 从正文提取日期
    date_match = re.search(r"(\d{4}-\d{2}-\d{2})", result["body"])
    if date_match and not date_str:
        date_str = date_match.group(1)
    
    # 创建文件夹时使用提取的日期
    notice_folder = get_notice_folder(
        self.attachment_dir, self.SITE_NAME, date_str or "", title
    )
```

**适用场景**：
- 列表页只有招标编号、截止时间，没有发布日期
- 列表页使用相对日期（如"3 天前"），需要详情页的绝对日期
- 列表页日期格式不规范，详情页才有标准格式

---

## 附件链接三种模式

`smart_attachment_finder.py` 支持三种附件链接模式：

| 模式 | HTML 特征 | 检测方法 | 典型网站 |
|------|----------|----------|----------|
| **1. 直接链接型** | `<a href="file.pdf">下载</a>` | `locator("a[href*='.pdf']")` | 淮安市公共资源 |
| **2. 按钮点击型** | `<a href="javascript:void(0)">下载</a>` | `expect_download() + click()` | 国家电网 ECP2.0 |
| **3. 动态下载 URL 型** | `<a href="/download.action?id=xxx">招标公告.pdf</a>` | **扫描 link text 是否以扩展名结尾** | 上海公共资源、淮安市公共资源 |

**模式 2 详解**（按钮点击型）：
- 特征：按钮 href 为 `javascript:void(0)`，点击后触发下载
- **注意**：某些网站（如国家电网）有多个下载按钮时，部分按钮可能是"伪按钮"（如"招标公告及投标邀请函"），点击后不触发下载
- **解决方案**：代码会自动跳过失败的按钮，并在每次按钮点击后重新加载页面以恢复状态
- 代码位置：`smart_attachment_finder.py` 第 396-470 行（`click_and_download` 函数）

**模式 3 详解**（2026-04-13 发现）：
- 特征：链接文本包含完整文件名（如`招标公告.pdf`），但 href 是动态 action URL
- 检测方法：`策略 2: 查找链接文本包含扩展名但 href 不包含的`
- 代码位置：`smart_attachment_finder.py` 第 156-210 行
- 验证：提取的文件名必须**以支持的扩展名结尾**（排除 URL 参数中的假匹配）

```python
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
```

**常见陷阱**：
- 分享链接含扩展名参数（如`share.php?pic=logo.png`）→ 验证文件名必须**以扩展名结尾**
- 相同文件名不同附件（如两份 PDF 都叫`downloadztbattach`）→ 去重时优先使用 `att.name`（包含扩展名）而非 URL

---

## 新站点附件下载检查清单

接入新站点时，必须用 `playwright-cli` 验证附件链接模式：

```bash
# 1. 打开详情页
playwright-cli open "详情页 URL" --headed

# 2. 查看页面是否有附件链接
playwright-cli snapshot

# 3. 检查附件链接类型
#  - 直接链接型：href 包含完整文件名和扩展名
#  - 按钮点击型：href="javascript:void(0)" + onclick 含 download 关键词
#  - 动态下载 URL 型：链接文本包含扩展名，href 是 action URL

# 4. 确认模式后，爬虫代码必须正确处理：
# 直接链接型 → 无需特殊处理，smart_attachment_finder 自动检测
# 按钮点击型 → 无需特殊处理，smart_attachment_finder 自动检测
# 动态下载 URL 型 → 无需特殊处理，smart_attachment_finder 策略 2 已支持
```

**爬虫代码模板**：
```python
def _download_attachments(self, page, folder) -> List[str]:
    """下载附件：调用智能检测模块"""
    from utils.smart_attachment_finder import download_attachments
    downloaded, skipped = download_attachments(
        page, str(folder), self.BASE_URL, max_files=5
    )
    return downloaded
```

---

## 核心经验与最佳实践

### 1. 附件下载与 AI 摘要

**核心原则**：附件下载、AI 摘要、HTML 报告是三个独立环节。

```
爬取公告 → 下载附件 (可能失败) → 生成 AI 摘要 (需要有效内容) → 生成 HTML 报告 (包含所有公告)
```

**AI 摘要生成条件**（必须满足至少一项）：
- `enable_ai_summary=True`
- `result["body"]` 非空（网页正文提取成功）
- `result["attachments"]` 有值 **且** 附件内容读取成功（`read_file_content()` 返回值不以 `[` 开头）

**常见现象**：
| 现象 | 原因 |
|------|------|
| HTML 报告有公告，但 attachments 无文件 | 附件下载失败（需登录、动态链接、网络问题）— 正常 |
| 附件下载成功，但无 AI 摘要 | 网页正文为空 + 附件读取失败 — 正常 |

**附件下载实现**（偶尔有附件的网站必须覆盖）：
```python
def _download_attachments(self, page, folder) -> List[str]:
    from utils.smart_attachment_finder import download_attachments
    downloaded, skipped = download_attachments(page, str(folder), self.BASE_URL, max_files=5)
    return downloaded
```
> 基类默认实现返回空列表。参考 `scrapers/changzhou.py`、`scrapers/nmgpower.py`

---

### 2. 标题提取与关键词过滤

**过滤流程**：
```
列表页提取标题 → 创建 Notice 对象 → 关键词过滤 → 去重 → 处理详情页
```

**关键规则**：
- 标题清洗必须在 `scrape_list()` 中完成（移除类型前缀、特殊字符等）
- 关键词过滤使用 `Notice.title`，所以清洗必须在创建 Notice 之后、过滤之前完成
- 不要在 `fetch_detail_full()` 中修改标题

**示例**（365 招标网移除类型前缀）：
```python
title = re.sub(r'^(服务 | 货物 | 工程)\s*', '', title)
notices.append(Notice(title=title[:200], ...))
```

---

### 3. 多栏目网站处理

**识别特征**：网站首页有多个独立栏目入口（如"国企采购"、"建设工程"等）

**处理策略**：
1. 定义 `CATEGORIES` 字典，列出所有栏目 URL 和名称
2. 在 `scrape_list()` 中遍历所有栏目
3. 每个栏目的公告合并到同一个 Notice 列表

参考 `scrapers/shggzy.py`

---

### 4. URL 参数设计原则

**核心原则**：不要在 URL 参数层面硬编码过滤，让 AI 在探索网页时自行判断。

**典型场景**：国铁采购平台
- URL 参数 `noticeType=01/02/03` 分别对应招标/中标/变更公告
- 用户可能需要"项目公告 + 变更公告"，无法用单个 URL 参数实现
- **解决方案**：URL 不指定 `noticeType`，获取所有类型，让 AI 根据标题/内容过滤

**正确做法**：
```python
# ❌ 错误：硬编码 noticeType，只能获取一种类型
"url": "https://...?noticeType=02"

# ✅ 正确：不指定 noticeType，让 AI 自行判断
"url": "https://...?"
```

**好处**：
- 灵活：用户需求变化时无需修改配置
- 准确：AI 基于完整标题和内容判断
- 可扩展：新增公告类型时无需改代码

---

### 5. 累积模式 vs 覆盖模式

**覆盖模式**（已禁用）：每次运行删除旧文件夹，只保留最新数据  
**累积模式**（当前默认）：保留所有历史数据

**切换方式**：修改 `master.py` 第 331-332 行，注释/取消注释 `_cleanup_old_folders()` 调用

---

### 6. 滑块验证处理

**识别特征**：页面出现"拖动滑块完成验证"、"拼图验证"等提示

**处理策略**：
1. 检测 body 文本是否包含验证关键词（captcha、slider、验证、拖动、拼图）
2. 检测到验证则刷新页面，重复 2-3 次后通常会自动消失
3. 如果多次刷新仍有验证，可能需要人工介入或更换 IP

**参考实现**（`scrapers/cr95306.py`）：
```python
def _check_slider_captcha(self, page: Page) -> bool:
    """检查是否出现滑块验证"""
    captcha_indicators = ["captcha", "slider", "验证", "拖动", "拼图"]
    try:
        body_text = page.locator("body").first.inner_text(timeout=2000).lower()
        return any(ind in body_text for ind in captcha_indicators)
    except Exception:
        return False

def _goto_with_retry(self, page: Page, url: str, max_retries: int = 3) -> bool:
    """打开 URL，如果遇到滑块验证则刷新重试"""
    for attempt in range(max_retries):
        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 8))
        
        if self._check_slider_captcha(page):
            print(f"检测到滑块验证，第 {attempt + 1} 次刷新...")
            page.reload(wait_until="domcontentloaded", timeout=self.timeout_ms)
            self.wait_for_spa(page, 5)
            continue
        return True
    return False
```

---

### 7. 调试与排错

**爬虫返回 0 条时的排查顺序**：
1. **验证 URL**：`playwright-cli open <URL>` + `eval` 检查列表数量 → 输出 0 = URL 错误
2. **检查选择器**：`page.evaluate()` 全局提取 → 输出 0 = 选择器不匹配
3. **检查日期格式**：查看页面实际日期格式，调整正则
4. **关闭关键词过滤**：`scrape_list(target_date=None)` 测试
5. **检查是否需要登录**：页面文本含"请登录"、"登录后查看"
6. **检查滑块验证**：页面含"验证"、"拖动"等关键词 → 使用重试机制

**常见错误**：
| 错误 | 解决方案 |
|------|----------|
| `url is not defined` | 用 `self.config.get("url")` |
| JS 转义失败 | CSS 选择器放入 JS 变量 |
| locator 返回 0 | 改用 `page.evaluate()` |
| 翻页数据相同 | 测试翻页 URL 模式 |
| 详情页跳转登录 | 标记 `login_required: True` |
| AI 摘要生成失败 | 检查 `settings.json` 中的 API Key |
| 滑块验证阻挡 | 刷新页面 2-3 次，参考上方"滑块验证处理" |

**调试技巧**：
```bash
# 显示浏览器窗口
python master.py --sites {site_id} --headed

# 禁用并行
python master.py --sites {site_id} --no-parallel

# 增加超时
python master.py --sites {site_id} --timeout-ms 60000
```

---

## 核心原则

**先验证，再编码；每步测试，不跳过。**

1. 用 `playwright-cli` 验证网站结构
2. 先测试列表页 URL 是否有数据
3. 再编写爬虫脚本
4. 测试单爬虫
5. 最后集成测试

**通用性优先**：
- 优先使用 `page.evaluate()` 而非 CSS 选择器
- 正文提取让 AI 处理噪音，不写复杂过滤逻辑
- 附件下载失败不中断流程
- 日期格式兼容多种表达

**经验提示**：
- 网站改版时，列表页提取逻辑最容易失效，需要重新验证
- 附件下载失败率可能达 30%+，这是正常的
- AI 摘要生成失败时，检查 API Key 和网络
