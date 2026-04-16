"""
bid-scraper-system / master.py
==============================
总调度器：
1. 遍历所有注册站点，并发（或串行）运行爬虫
2. 过滤今天/昨天的公告
3. 生成 HTML 报告
4. 保存 HTML 到文件
5. 调用 email-skill 发送邮件
"""

from __future__ import annotations
import json
import sys
import datetime
import argparse
import logging
import traceback
from pathlib import Path
from typing import List
import time

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

from config.config import SITE_REGISTRY, EMAIL_CONFIG_PATH, SETTINGS
from scrapers import Notice
from scrapers.registry import SCRAPER_REGISTRY
from scrapers import BaseScraper


# ============================================================
# HTML 报告生成
# ============================================================

def make_html_report(all_notices: List[Notice], run_date: str, all_sites: list = None) -> str:
    """生成美观的 HTML 报告，包含 10 个子表格（5 个站点 + 扩展位）"""

    # 按 site 分组，保留顺序
    from collections import OrderedDict
    by_site = OrderedDict()
    for n in all_notices:
        key = (n.site_id, n.site_name)
        by_site.setdefault(key, []).append(n)

    # 补充所有站点（含 0 公告的）
    if all_sites:
        for cfg in all_sites:
            key = (cfg["id"], cfg["name"])
            by_site.setdefault(key, [])

    rows_html = ""
    table_idx = 0
    for (site_id, site_name), notices in by_site.items():
        table_idx += 1
        if not notices:
            # 无公告时显示一行提示
            rows_html += f"""
        <div class="site-block">
            <h2>{escape_html(site_name)} <span class="count">(0 条)</span></h2>
            <details>
                <summary class="expand-summary">点击展开 0 条公告</summary>
                <table>
                    <thead>
                        <tr>
                            <th style="width:110px">时间</th>
                            <th style="width:40%">招标标题</th>
                            <th>正文摘要</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td colspan="3" style="text-align:center; color:#aaa; padding:24px;">
                                今日无匹配公告
                            </td>
                        </tr>
                    </tbody>
                </table>
            </details>
        </div>"""
            continue
        notice_rows = ""
        for n in notices:
            # 优先显示 AI 摘要，其次正文，最后显示无内容
            if n.ai_summary:
                # 结构化摘要处理：换行转<br>，【xxx】加粗
                summary_html = escape_html(n.ai_summary)
                summary_html = summary_html.replace("\n", "<br>")  # 换行
                summary_html = summary_html.replace("[", "<b>").replace("]", "</b>")  # 【xxx】加粗
                body_cell = summary_html  # 不加"AI 摘要"前缀
            elif n.body_preview:
                body_cell = escape_html(n.body_preview)
            else:
                body_cell = "（无正文）"

            # 附件信息
            attachment_info = ""
            if n.attachments:
                attachment_count = len(n.attachments)
                attachment_info = f" <span style='color:#1a73e8;'>[附]{attachment_count}个附件</span>"

            notice_rows += f"""
            <tr>
                <td class="num">{n.date_str}</td>
                <td class="title"><a href="{escape_attr(n.url)}" target="_blank">{escape_html(n.title)}</a>{attachment_info}</td>
                <td class="body">{body_cell}</td>
            </tr>"""
        rows_html += f"""
        <div class="site-block">
            <h2>{escape_html(site_name)} <span class="count">({len(notices)} 条)</span></h2>
            <details>
                <summary class="expand-summary">点击展开 {len(notices)} 条公告</summary>
                <table>
                    <thead>
                        <tr>
                            <th style="width:110px">时间</th>
                            <th style="width:40%">招标标题</th>
                            <th>正文摘要</th>
                        </tr>
                    </thead>
                    <tbody>{notice_rows}
                    </tbody>
                </table>
            </details>
        </div>"""

    total = sum(len(ns) for ns in by_site.values())
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>招标公告日报 {run_date}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Microsoft YaHei', 'PingFang SC', sans-serif;
         background: #f5f7fa; color: #333; font-size: 14px; line-height: 1.6; }}
  .container {{ max-width: 1200px; margin: 0 auto; padding: 20px; }}
  .header {{ background: linear-gradient(135deg, #1a73e8, #0d47a1);
             color: white; padding: 24px 30px; border-radius: 12px; margin-bottom: 24px; }}
  .header h1 {{ font-size: 22px; margin-bottom: 6px; }}
  .header p {{ opacity: 0.85; font-size: 13px; }}
  .summary {{ display: flex; gap: 20px; margin-bottom: 24px; flex-wrap: wrap; }}
  .summary-card {{ background: white; border-radius: 10px; padding: 16px 22px; flex: 1; min-width: 140px;
                  box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
  .summary-card .num {{ font-size: 28px; font-weight: 700; color: #1a73e8; }}
  .summary-card .label {{ font-size: 12px; color: #888; margin-top: 2px; }}
  .site-block {{ background: white; border-radius: 12px; margin-bottom: 20px;
                 box-shadow: 0 2px 8px rgba(0,0,0,0.08); overflow: hidden; }}
  .site-block h2 {{ background: #f8f9fa; padding: 14px 22px; font-size: 15px; font-weight: 600;
                   border-bottom: 1px solid #eee; color: #1a1a1a; }}
  .site-block h2 .count {{ font-weight: 400; color: #888; font-size: 12px; margin-left: 6px; }}
  .expand-summary {{ cursor: pointer; padding: 8px 0; color: #1a73e8; font-weight: 500; }}
  .expand-summary:hover {{ color: #1557b0; }}
  details[open] .expand-summary {{ margin-bottom: 10px; border-bottom: 1px solid #eee; padding-bottom: 10px; }}
  table {{ width: 100%; border-collapse: collapse; display: table; }}
  th {{ background: #f0f4ff; padding: 10px 14px; text-align: left; font-weight: 600;
        font-size: 13px; color: #555; border-bottom: 2px solid #e8ecf4; }}
  td {{ padding: 10px 14px; border-bottom: 1px solid #f0f0f0; vertical-align: top; }}
  td.num {{ white-space: nowrap; color: #888; font-size: 12px; width: 110px; }}
  td.title a {{ color: #1a56db; text-decoration: none; }}
  td.title a:hover {{ text-decoration: underline; }}
  td.body {{ font-size: 12px; color: #666; max-width: 400px; }}
  tr:hover td {{ background: #fafbff; }}
  @media (max-width: 768px) {{ table {{ font-size: 12px; }} td, th {{ padding: 8px; }} }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>招标公告日报</h1>
    <p>统计日期：{run_date} &nbsp;|&nbsp; 数据来源：{len(by_site)} 个平台 &nbsp;|&nbsp; 共 {total} 条公告</p>
  </div>

  <div class="summary">
    <div class="summary-card">
      <div class="num">{total}</div>
      <div class="label">公告总数</div>
    </div>
    <div class="summary-card">
      <div class="num">{len(by_site)}</div>
      <div class="label">监测平台</div>
    </div>
  </div>

  {rows_html}

</div>
</body>
</html>"""
    return html


def escape_html(text: str) -> str:
    if not text:
        return ""
    return (text
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;"))


def escape_attr(text: str) -> str:
    if not text:
        return ""
    return (text
        .replace("&", "&amp;")
        .replace('"', "&quot;"))


# ============================================================
# 清理旧文件夹（覆盖模式）
# ============================================================

def _cleanup_old_folders(attachment_base: str, site_name: str, target_date: str, new_notices: list) -> None:
    """
    爬取成功后，清理对应日期的旧文件夹（保留最新数据）

    参数:
        attachment_base: 附件根目录
        site_name: 站点名称
        target_date: 目标日期
        new_notices: 新爬取的 Notice 列表
    """
    from pathlib import Path
    import shutil
    import re

    def sanitize_filename(name: str) -> str:
        """清理文件名中的非法字符，限制长度"""
        if not name:
            return "unnamed"
        safe = re.sub(r'[\\/:*?"<>|]', "_", name)
        safe = safe.strip(". ")
        return safe[:80] if safe else "unnamed"

    safe_site = sanitize_filename(site_name)
    site_dir = Path(attachment_base) / safe_site

    if not site_dir.exists():
        return

    # 获取新公告的标题集合
    new_titles = set(n.title.strip().lower() for n in new_notices)

    # 查找对应日期的所有旧文件夹
    pattern = f"{target_date}_*"
    old_folders = list(site_dir.glob(pattern))

    deleted_count = 0
    for folder in old_folders:
        if folder.is_dir():
            # 提取标题（文件夹名格式：YYYY-MM-DD_标题）
            folder_name = folder.name
            title_part = folder_name[len(target_date) + 1:]  # 去掉 "YYYY-MM-DD_"

            # 如果标题不在新数据中，删除旧文件夹
            if title_part.strip().lower() not in new_titles:
                try:
                    shutil.rmtree(folder)
                    deleted_count += 1
                except Exception as e:
                    logger.warning(f"[删除失败] {folder}: {e}")

    if deleted_count > 0:
        logger.info(f"[覆盖] 清理了 {deleted_count} 个旧的{target_date}文件夹")


# ============================================================
# 主运行函数
# ============================================================

def _scrape_single_site(
    cfg: dict,
    headless: bool,
    timeout_ms: int,
    wait_sec: int,
    attachment_base: str,
    enable_ai_summary: bool,
    target_date: str = None,
    site_target_date: str = None,
) -> tuple:
    """
    抓取单个站点（用于并行执行）

    参数:
      target_date: 全局目标日期
      site_target_date: 站点特定目标日期（优先级高于全局）

    返回：(site_id, site_name, notices, error)

    注意：缓存检查由大模型在调用前完成，本函数只负责爬取
    """
    site_id = cfg["id"]
    site_name = cfg["name"]

    try:
        from scrapers.registry import SCRAPER_REGISTRY

        scraper_cls = SCRAPER_REGISTRY.get(site_id)

        if scraper_cls is None:
            logger.warning(f"[{site_id}] 爬虫类未注册：{site_name}")
            return (site_id, site_name, [], "未注册爬虫")

        cfg_copy = cfg.copy()
        cfg_copy["wait_sec"] = wait_sec

        scraper = scraper_cls(
            cfg_copy,
            headless=headless,
            timeout_ms=timeout_ms,
            attachment_dir=str(attachment_base),
            enable_ai_summary=enable_ai_summary,
        )

        # 确定目标日期：站点特定 > 全局 > 默认（今天 + 昨天）
        final_target_date = site_target_date or target_date

        # 执行爬取
        logger.info(f"[{site_id}] 开始爬取 {site_name} ({final_target_date or '今天 + 昨天'})")
        notices = scraper.scrape(fetch_detail=True, target_date=final_target_date)

        # 爬取成功后，清理对应日期的旧文件夹（覆盖模式）
        # 已禁用：用户反馈需要累积模式，保留所有历史数据
        # if final_target_date and notices:
        #     _cleanup_old_folders(attachment_base, site_name, final_target_date, notices)

        logger.info(f"[{site_id}] 爬取成功，获取 {len(notices)} 条公告")
        return (site_id, site_name, notices, None)

    except Exception as e:
        error_detail = f"{type(e).__name__}: {str(e)}\n{traceback.format_exc()}"
        logger.error(f"[{site_id}] 爬取失败：{site_name}\n{error_detail}")
        return (site_id, site_name, [], str(e))




def run_master(
    site_ids: List[str] | None = None,
    output_html: str = "",
    send_email: bool = True,
    headless: bool = True,
    enable_ai_summary: bool = True,
    timeout_ms: int = 40000,
    wait_sec: int = 8,
    target_date: str = None,           # 全局日期（所有站点）
    site_target_dates: dict = None,    # 每个站点的目标日期 {site_id: "YYYY-MM-DD"}
    parallel: bool = True,
    max_workers: int = 3,

) -> dict:
    """
    运行总调度器。

    参数:
      site_ids:   要抓的站点 ID 列表（None = 全部）
      output_html: HTML 报告保存路径
      send_email: 是否发送邮件
      headless:   是否无头模式
      enable_ai_summary: 是否启用 AI 摘要（默认 True）
      target_date: 目标日期（格式 YYYY-MM-DD），None 则使用今天和昨天（全局）
      site_target_dates: 每个站点的目标日期 {"sinopec": "2026-04-08", "trade365": "2026-04-07"}
      parallel:   是否并行执行（默认 True）
      max_workers: 并行进程数（默认 3）

    """
    run_datetime = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    today = datetime.date.today().strftime("%Y-%m-%d")
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")

    # 附件保存目录
    attachment_base = Path(__file__).parent / "attachments"

    # 显示信息
    if target_date:
        date_info = f"目标日期：{target_date}"
    else:
        date_info = f"今日：{today} | 昨日：{yesterday}"

    logger.info(f"[{run_datetime}] 招标公告日报开始运行")
    logger.info(f"目标站点：{site_ids or '全部'}")
    logger.info(date_info)
    logger.info(f"执行模式：{'并行' if parallel else '串行'}（{max_workers} 个进程）")
    if enable_ai_summary:
        logger.info("[AI] AI 摘要：开启（详情页 + 附件 + AI 摘要）")
    logger.info("-" * 50)

    # 选择要运行的站点
    targets = [s for s in SITE_REGISTRY if site_ids is None or s["id"] in site_ids]
    if not targets:
        logger.error("ERROR: 没有找到匹配的站点，请检查 site_ids")
        return {"success": False, "error": "no sites matched"}

    all_notices: List[Notice] = []
    site_results: dict = {}

    if parallel and len(targets) > 1:
        # 并行执行
        from multiprocessing import Pool

        with Pool(processes=min(max_workers, len(targets))) as pool:
            args_list = [
                (cfg, headless, timeout_ms, wait_sec, str(attachment_base), enable_ai_summary,
                 target_date, site_target_dates.get(cfg["id"]) if site_target_dates else None)
                for cfg in targets
            ]
            results = pool.starmap(_scrape_single_site, args_list)

        for site_id, site_name, notices, error in results:
            if error:
                site_results[site_id] = {"name": site_name, "error": error, "ok": False}
                logger.error(f"[{site_id}] {site_name}: {error[:60]}")
            else:
                all_notices.extend(notices)
                site_results[site_id] = {"name": site_name, "total": len(notices), "ok": True}
                status = "[OK]" if notices else "[--]"
                logger.info(f"{status} [{site_id}] {site_name}: {len(notices)} 条")
                if notices:
                    for n in notices[:2]:
                        logger.info(f"    [{n.date_str}] {n.title[:50]}")

    else:
        # 串行执行
        for cfg in targets:
            site_id = cfg["id"]
            site_name = cfg["name"]
            logger.info(f"抓取 [{site_id}] {site_name} ...")

            site_id, site_name, notices, error = _scrape_single_site(
                cfg, headless, timeout_ms, wait_sec, str(attachment_base), enable_ai_summary,
                target_date, site_target_dates.get(cfg["id"]) if site_target_dates else None
            )

            if error:
                site_results[site_id] = {"name": site_name, "error": error, "ok": False}
                logger.error(f"{error[:80]}")
            else:
                all_notices.extend(notices)
                site_results[site_id] = {"name": site_name, "total": len(notices), "ok": True}
                status = "[OK]" if notices else "[--]"
                logger.info(f"{status} 获取 {len(notices)} 条")
                if notices:
                    for n in notices[:3]:
                        logger.info(f"    [{n.date_str}] {n.title[:60]}")

    # 生成 HTML
    html_report = make_html_report(all_notices, run_datetime, all_sites=targets)

    # 保存 HTML
    if output_html:
        Path(output_html).parent.mkdir(parents=True, exist_ok=True)
        Path(output_html).write_text(html_report, encoding="utf-8")
        logger.info(f"HTML 已保存：{output_html}")

    # 发邮件
    email_sent = False
    if send_email:
        date_label = target_date or today
        email_sent = _send_email(html_report, date_label, total=len(all_notices), site_count=len(targets))

    # 汇总
    ok_count = sum(1 for r in site_results.values() if r.get("ok"))
    logger.info(f"="*50)
    logger.info(f"[OK] 完成！成功 {ok_count}/{len(targets)} 个站点，共 {len(all_notices)} 条公告")
    if email_sent:
        logger.info("邮件已发送")
    logger.info(f"HTML 报告：{output_html}")
    logger.info(f"附件目录：{attachment_base}")

    return {
        "success": True,
        "total": len(all_notices),
        "site_results": site_results,
        "html_saved": bool(output_html),
        "email_sent": email_sent,
        "run_date": run_datetime,
    }


def _send_email(html_content: str, date_str: str, total: int, site_count: int) -> bool:
    """通过 email-skill 发送 HTML 报告"""
    # 加载 email 配置
    email_cfg_path = Path(EMAIL_CONFIG_PATH)
    if not email_cfg_path.exists():
        logger.warning("[邮件配置] 邮件配置不存在，跳过发送")
        return False

    try:
        cfg = json.loads(email_cfg_path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error(f"[邮件配置] 读取失败：{e}")
        return False

    to_email = cfg.get("default_to", cfg.get("from_email", ""))
    subject = f"招标公告日报 {date_str}（共 {total} 条，{site_count} 个平台）"

    # 构造纯文本备用
    plain_text = f"招标公告日报 {date_str}\n共 {total} 条公告，来自 {site_count} 个平台。"

    # 调用 email-smtp skill 的发送脚本
    email_script = Path(__file__).parent.parent / "email-smtp" / "send_email.py"
    if not email_script.exists():
        email_script = Path(EMAIL_CONFIG_PATH).parent / "send_email.py"

    if not email_script.exists():
        logger.error(f"[邮件发送] 脚本不存在：{email_script}")
        return False

    # 写临时 HTML 文件供邮件发送
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", suffix=".html", delete=False, encoding="utf-8") as f:
        f.write(html_content)
        html_path = f.name

    import subprocess
    try:
        result = subprocess.run(
            [
                sys.executable, str(email_script),
                "--subject", subject,
                "--html-file", html_path,
                "--body", plain_text,
            ],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode == 0:
            logger.info(f"[邮件发送] 成功发送至 {to_email}")
            return True
        else:
            stderr_msg = result.stderr[:200] if result.stderr else '未知错误'
            logger.error(f"[邮件发送] 失败：{stderr_msg}")
            return False
    except subprocess.TimeoutExpired:
        logger.error("[邮件发送] 超时（60 秒）")
        return False
    except Exception as e:
        logger.error(f"[邮件发送] 异常：{e}")
        return False
    finally:
        import os
        try:
            os.unlink(html_path)
        except Exception:
            pass


# ============================================================
# CLI 入口
# ============================================================

if __name__ == "__main__":
    p = argparse.ArgumentParser(description="招标公告日报 - 总调度器")
    p.add_argument("--sites", nargs="+", default=None,
                   help="站点 ID 列表，如 sgcc_ecp2 sinopec trade365")
    p.add_argument("--date", default=None,
                   help="目标日期（格式 YYYY-MM-DD），默认今天 + 昨天")
    p.add_argument("--site-dates", type=str, default=None,
                   help='每个站点的目标日期（JSON 格式）')
    p.add_argument("--output", default="",
                   help="HTML 报告保存路径")
    p.add_argument("--no-email", action="store_true", help="跳过邮件发送")
    p.add_argument("--headed", action="store_true", help="显示浏览器窗口")
    p.add_argument("--no-ai", action="store_true", help="禁用 AI 摘要")
    p.add_argument("--no-parallel", action="store_true", help="禁用并行（串行执行）")
    p.add_argument("--workers", type=int, default=3,
                   help="站点间并行进程数（默认 3）")
    p.add_argument("--timeout-ms", type=int, default=40000)
    p.add_argument("--wait-sec", type=int, default=8)

    args = p.parse_args()

    if not args.output:
        default_dir = SETTINGS.get("output_dir", str(Path(__file__).parent / "reports"))
        date_str = args.date or datetime.date.today().strftime("%Y-%m-%d")
        args.output = f"{default_dir}/bid_report_{date_str}.html"

    # 解析站点日期
    site_target_dates = None
    if args.site_dates:
        try:
            site_target_dates = json.loads(args.site_dates)
        except Exception as e:
            logger.warning(f"--site-dates JSON 解析失败：{e}")

    result = run_master(
        site_ids=args.sites,
        output_html=args.output,
        send_email=not args.no_email,
        headless=not args.headed,
        enable_ai_summary=not args.no_ai,
        timeout_ms=args.timeout_ms,
        wait_sec=args.wait_sec,
        target_date=args.date,
        site_target_dates=site_target_dates,
        parallel=not args.no_parallel,
        max_workers=args.workers,

    )
    sys.exit(0 if result.get("success") else 1)
