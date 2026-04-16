"""
bid-scraper-system / config / config.py
========================================
站点注册表和全局配置
"""

import json
import os
from pathlib import Path

# ============================================================
# 站点注册表
# ============================================================

SITE_REGISTRY = [
    {
        "id": "sinopec",
        "name": "中国石油化工集团",
        "url": "https://ec.sinopec.com/pub/index.jsp",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "trade365",
        "name": "365 招标网",
        "url": "http://www.365trade.com.cn/zbgg/index_1.jhtml",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "cr95306",
        "name": "国铁采购平台 95306",
        # 项目公告和变更公告列表页，不指定 noticeType，让 AI 在探索时自行判断公告类型
        "url": "https://cg.95306.cn/baseinfor/notice/toBuyNoticeMore?bidType=01&transactionType=01&navigation=c",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "sgcc_ecp2",
        "name": "国家电网 ECP2.0（招标采购公告）",
        "url": "https://ecp.sgcc.com.cn/ecp2.0/portal/#/list/list-com/2018032600000014_5_20180502001",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "chdtp",
        "name": "国家电投（华电集团）电子商务平台",
        "url": "https://www.chdtp.com/pages/wzglS/cgxx/caigou.jsp",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "shggzy",
        "name": "上海公共资源交易平台",
        "url": "https://www.shggzy.com/jyxx.jhtml",
        "is_spa": True,
        "wait_sec": 6,
    },
    {
        "id": "changzhou",
        "name": "常州公共资源交易网",
        "url": "http://ggzy.xzsp.changzhou.gov.cn/zbjh/lawInfo.html",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "huaian",
        "name": "淮安市公共资源交易中心",
        "url": "https://ggzy.huaian.gov.cn/jyxx/tradeInfo.html",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "nmgpower",
        "name": "内蒙古电力集团电子商务系统",
        "url": "http://impc.e-bidding.org/nmcms/category/bulletinList.html?dates=300&categoryId=88&page=1",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "cairui",
        "name": "上海财瑞招投标平台",
        "url": "https://www.cairuibidding.com.cn/CrZtb/portalweb/news",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "csg",
        "name": "南方电网供应链统一服务平台",
        "url": "https://www.bidding.csg.cn/zbcg/index.jhtml",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "xlzb",
        "name": "江苏兴力工程管理有限公司",
        "url": "https://bid.js.sgcc.com.cn/xlzb/initMain.action?ZZXZ=XLZB",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "sgcc_etp",
        "name": "国网公司电子商务平台",
        "url": "https://sgccetp.com.cn/portal/#/list/list-com/2018032600000014_5_20180502001/old/22",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "youzhicai",
        "name": "优质采电子招标投标与采购平台",
        "url": "https://www.youzhicai.com/s/1_1_0_0_.html",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "bidizhaobiao",
        "name": "比地招标网（上海华谊）",
        "url": "https://www.bidizhaobiao.com/rmqy/shhyjt_zbcg",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "ceec",
        "name": "中国能源建设集团",
        "url": "https://ec.ceec.net.cn/HomeInfo/ProjectList.aspx?InfoLevel=MQA=&bigType=QwBHAFkARwA=&smallType=ZwBjAA==",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "dlzb",
        "name": "上海地铁采购 (dlzb)",
        "url": "https://zbcc.dlzb.com/",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "chinatelecom",
        "name": "中国电信阳光采购网",
        "url": "https://caigou.chinatelecom.com.cn/search",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "gemdale",
        "name": "金地集团电子商务平台",
        "url": "https://ecp.gemdale.com/gemdale-web/inviteCtrl/list",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "yuexiu",
        "name": "越秀地产招采平台",
        "url": "https://zc.yuexiuproperty.cn/yuexiu/bid-notice",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "cyzb",
        "name": "苏电产业智慧采购平台",
        "url": "https://bid.js.sgcc.com.cn/cyzb/fwdt/index.html#/notice/list?id=2",
        "is_spa": True,
        "wait_sec": 6,
    },
    {
        "id": "zbytb",
        "name": "中国招标与采购网",
        "url": "https://www.zbytb.com/search/?key=招标",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "baohuabidding",
        "name": "上海宝华国际招标",
        "url": "https://www.baohuabidding.cn/shbhgjzb/jyxx/018001/trade_notice.html",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "cgnpc",
        "name": "中广核电子商务平台",
        "url": "https://ecp.cgnpc.com.cn/zbgg.html",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "shabidding",
        "name": "上海国际投标",
        "url": "https://www.shabidding.com/shgjzb/pc/secondaryPage/news.html?num=0",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "fosun",
        "name": "豫园股份",
        "url": "https://ep.fosunproperty.com:8888/index/group_zblist.aspx",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "cuecp",
        "name": "中国联通电子商务平台",
        "url": "https://www.cuecp.cn/#/register/Supplierannouncement",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "ctg",
        "name": "中国三峡集团",
        "url": "https://eps.ctg.com.cn/",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "jxzcw",
        "name": "江西采购网",
        "url": "http://jxzcw.com.cn/index.php?m=home&c=Lists&a=index&tid=3",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "jxsggzy",
        "name": "江西省公共资源交易网",
        "url": "https://www.jxsggzy.cn/jyxx/trade.html?catetype=jygg",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "hzxcets",
        "name": "杭州运达能源",
        "url": "https://hzxcets.com/cmsgongkaizb/index.html",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "nantong",
        "name": "南通市公共资源交易网",
        "url": "https://ggzyjy.nantong.gov.cn/jyxx/tradeInfo.html",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "chnenergy",
        "name": "国能 e 招",
        "url": "http://www.chnenergybidding.com.cn/bidweb/",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "crecgec",
        "name": "鲁班网",
        "url": "https://eproport.crecgec.com/#/home",
        "is_spa": True,
        "wait_sec": 8,
        "headed": True,  # 需要 headed 模式
    },
    {
        "id": "aecc",
        "name": "中国航发",
        "url": "https://ebidding.aecc-mall.com/cms/channel/ywgg1/index.htm",
        "is_spa": False,
        "wait_sec": 6,
        "headed": True,  # 需要 headed 模式绕过反爬
    },
    {
        "id": "powerchina",
        "name": "中国电建",
        "url": "https://bid.powerchina.cn/index",
        "is_spa": False,
        "wait_sec": 8,
        "headed": True,  # 需要 headed 模式绕过反爬
    },
    {
        "id": "cdt-ec",
        "name": "大唐集团",
        "url": "https://www.cdt-ec.com/notice/moreController/toMore?globleType=0",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "chng",
        "name": "中国华能集团",
        "url": "https://ec.chng.com.cn/channel/home/#/purchase",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "eavic",
        "name": "中航工业电子",
        "url": "https://ebid.eavic.com/cms/channel/ywgg1hw/index.htm",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "ceesc",
        "name": "电气智采",
        "url": "https://zc.ceesc.cn:19300/purchase/notice/adminNotice?type=zb",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "snjcsup",
        "name": "申能股份数字化集采平台",
        "url": "https://snjcsup.shenergy.net.cn/shenergyPortal/#/procurementColumn",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "xjsrm",
        "name": "许继数字",
        "url": "https://xjsrm.com/xjportal/documents/notice",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "quanzhou",
        "name": "泉州市公共资源交易网",
        "url": "https://ggzyjy.quanzhou.gov.cn/default/homePage.do?centerId=-1",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "cnncecp",
        "name": "中核集团电子采购平台",
        "url": "https://www.cnncecp.com/xzbgg/index.jhtml",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "sinochem",
        "name": "中化采购供应链平台",
        "url": "https://scm.esinochem.com/#/home",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "szecp",
        "name": "华润集团",
        "url": "https://www.szecp.com.cn/",
        "is_spa": False,
        "wait_sec": 6,
    },
    {
        "id": "ec_jsgx",
        "name": "江苏省公共资源交易平台",
        "url": "https://ec.jsgx.net/#/publicannouncement",
        "is_spa": True,
        "wait_sec": 8,
    },
    {
        "id": "minmetals",
        "name": "中国五矿集团有限公司供应链管理平台",
        "url": "https://ec.minmetals.com.cn/open/home/purchase-info?tabIndex=0",
        "is_spa": False,
        "wait_sec": 8,
        "login_required": True,  # 需要登录
    },
]

# ============================================================
# 全局配置加载（统一管理）
# ============================================================

SETTINGS_PATH = Path(__file__).parent / "settings.json"
EMAIL_CONFIG_PATH = Path(__file__).parent / "email.json"

# 全局缓存
_KEYWORDS = None
_API_CONFIG = None
_SETTINGS = None


def load_settings() -> dict:
    """加载全局设置（包含 keywords 和 api_config）"""
    global _SETTINGS
    if _SETTINGS is not None:
        return _SETTINGS

    if SETTINGS_PATH.exists():
        _SETTINGS = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    else:
        _SETTINGS = {}

    return _SETTINGS


def get_keywords() -> list:
    """获取关键词列表（全局缓存）"""
    global _KEYWORDS
    if _KEYWORDS is not None:
        return _KEYWORDS

    settings = load_settings()
    _KEYWORDS = settings.get("keywords", [])
    return _KEYWORDS


def get_api_config() -> dict:
    """获取 API 配置（支持环境变量覆盖）"""
    global _API_CONFIG
    if _API_CONFIG is not None:
        return _API_CONFIG

    settings = load_settings()
    _API_CONFIG = settings.get("api_config", {})

    # 环境变量覆盖（优先级最高）
    if os.getenv("DASHSCOPE_API_KEY"):
        _API_CONFIG["api_key"] = os.getenv("DASHSCOPE_API_KEY")
    if os.getenv("DASHSCOPE_API_BASE"):
        _API_CONFIG["api_base"] = os.getenv("DASHSCOPE_API_BASE")
    if os.getenv("DASHSCOPE_MODEL"):
        _API_CONFIG["model"] = os.getenv("DASHSCOPE_MODEL")

    # 默认值
    _API_CONFIG.setdefault("api_key", "")
    _API_CONFIG.setdefault("api_base", "https://coding.dashscope.aliyuncs.com/v1")
    _API_CONFIG.setdefault("model", "qwen3-coder-next")

    return _API_CONFIG


def get_email_config() -> dict:
    """获取邮箱配置"""
    if EMAIL_CONFIG_PATH.exists():
        return json.loads(EMAIL_CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


# 兼容旧代码：加载设置到 SETTINGS 变量
SETTINGS = load_settings()
