"""bid-scraper-system / scrapers / powerchina.py - 中国电建爬虫"""
from pathlib import Path
from typing import List
from . import BaseScraper, Notice, clean_text
from playwright.sync_api import Page


class PowerchinaScraper(BaseScraper):
    SITE_ID = "powerchina"
    SITE_NAME = "中国电建"
    BASE_URL = "https://bid.powerchina.cn"

    def scrape_list(self, target_date: str = None) -> List[Notice]:
        page = self.new_page()
        url = self.config.get("url", self.BASE_URL + "/index")
        page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        self.wait_for_spa(page, self.config.get("wait_sec", 8))
        notices = self._extract(page)
        page.close()
        return notices

    def _extract(self, page: Page) -> List[Notice]:
        notices = []
        # 文本解析型：[类型] 标题\n 发布日期：日期
        # 实际格式：
        # [工程类] 中国电建电建地产公司北京长安华曦府项目热力工程采购项目公开招标公告
        # 发布日期：2026-04-16
        js_code = r"""() => {
            const body = document.body.innerText;
            const lines = body.split('\n').filter(l => l.trim());
            const results = [];

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i].trim();

                // 匹配 [类型] 标题 格式
                if (!line.startsWith('[') || !line.includes(']')) continue;

                // 长度过滤
                if (line.length < 10 || line.length > 300) continue;

                // 跳过导航关键词
                if (line.includes('首页') || line.includes('登录') || line.includes('注册')) continue;
                if (line.includes('更多') || line.includes('选择类别')) continue;
                if (line.includes('请输入') || line.includes('搜索')) continue;

                // 查找下一行是否为日期行
                let dateStr = '';
                const nextLine = lines[i + 1]?.trim() || '';
                if (nextLine.startsWith('发布日期：')) {
                    const m = nextLine.match(/(\d{4}-\d{2}-\d{2})/);
                    if (m) {
                        dateStr = m[1];
                    }
                }

                if (dateStr) {
                    // 提取标题（去掉 [类型] 前缀）
                    const title = line.replace(/^\[[^\]]+\]\s*/, '').trim();
                    // 标题必须包含关键词
                    const hasKeyword = title.includes('招标') || title.includes('采购') ||
                                      title.includes('公告') || title.includes('询价') ||
                                      title.includes('中标') || title.includes('公示');
                    if (title && title.length > 5 && hasKeyword) {
                        results.push({
                            title: title,
                            date: dateStr
                        });
                    }
                }
            }
            return results;
        }"""
        try:
            items = page.evaluate(js_code)
        except Exception as e:
            print(f"[{self.SITE_NAME}] 列表提取失败：{e}")
            return notices

        print(f"  [提取] JS 返回 {len(items)} 条数据")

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
        result["body"] = f"标题：{title}\n日期：{date_str}"
        return result

    def _download_attachments(self, page: Page, folder: Path) -> List[str]:
        from utils.smart_attachment_finder import download_attachments
        downloaded, skipped = download_attachments(
            page, str(folder), self.BASE_URL, max_files=5
        )
        return downloaded
