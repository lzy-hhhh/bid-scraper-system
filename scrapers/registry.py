"""
bid-scraper-system / scrapers / registry.py
==========================================
爬虫注册表：site_id → Scraper 类映射
新增网站只需在此添加一条即可。
"""

from . import BaseScraper
from .sinopec import SinopecScraper
from .trade365 import Trade365Scraper
from .cr95306 import Cr95306Scraper
from .sgcc_ecp2 import SgccECP2Scraper
from .chdtp import ChdtpScraper
from .shggzy import ShggzyScraper
from .changzhou import ChangzhouScraper
from .huaian import HuaianScraper
from .nmgpower import NmgpowerScraper
from .cairui import CairuiScraper
from .csg import CsgScraper
from .xlzb import XlzbScraper
from .sgcc_etp import SgccEtpScraper
from .youzhicai import YouzhicaiScraper
from .bidizhaobiao import BidizhaobiaoScraper
from .ceec import CeecScraper
from .dlzb import DlzbScraper
from .chinatelecom import ChinatelecomScraper
from .gemdale import GemdaleScraper
from .yuexiu import YuexiuScraper
from .cyzb import CyzbScraper
from .zbytb import ZbytbScraper
from .baohuabidding import BaohuabiddingScraper
from .cgnpc import CgnpcScraper
from .shabidding import ShabiddingScraper
from .fosun import FosunScraper
from .cuecp import CuecpScraper
from .ctg import CtgScraper
from .jxzcw import JxzcwScraper
from .jxsggzy import JxsggzyScraper
from .hzxcets import HzxcetsScraper
from .nantong import NantongScraper
from .chnenergy import ChnenergyScraper
from .crecgec import CrecrecScraper
from .aecc import AeccScraper
from .powerchina import PowerchinaScraper
from .cdt_ec import CdtEcScraper
from .chng import ChngScraper
from .eavic import EavicScraper
from .ceesc import CeescScraper
from .snjcsup import SnjcsupScraper
from .xjsrm import XjsrmScraper
from .quanzhou import QuanzhouScraper
from .cnncecp import CnncecpScraper
from .sinochem import SinochemScraper
from .szecp import SzecpScraper
from .ec_jsgx import EcJsgxScraper
from .minmetals import MinmetalsScraper

SCRAPER_REGISTRY: dict[str, type[BaseScraper]] = {
    "sinopec":       SinopecScraper,
    "trade365":      Trade365Scraper,
    "cr95306":       Cr95306Scraper,
    "sgcc_ecp2":     SgccECP2Scraper,
    "chdtp":         ChdtpScraper,
    "shggzy":        ShggzyScraper,
    "changzhou":     ChangzhouScraper,
    "huaian":        HuaianScraper,
    "nmgpower":      NmgpowerScraper,
    "cairui":        CairuiScraper,
    "csg":           CsgScraper,
    "xlzb":          XlzbScraper,
    "sgcc_etp":      SgccEtpScraper,
    "youzhicai":     YouzhicaiScraper,
    "bidizhaobiao":  BidizhaobiaoScraper,
    "ceec":          CeecScraper,
    "dlzb":          DlzbScraper,
    "chinatelecom":  ChinatelecomScraper,
    "gemdale":       GemdaleScraper,
    "yuexiu":        YuexiuScraper,
    "cyzb":          CyzbScraper,
    "zbytb":         ZbytbScraper,
    "baohuabidding": BaohuabiddingScraper,
    "cgnpc":         CgnpcScraper,
    "shabidding":    ShabiddingScraper,
    "fosun":         FosunScraper,
    "cuecp":         CuecpScraper,
    "ctg":           CtgScraper,
    "jxzcw":         JxzcwScraper,
    "jxsggzy":       JxsggzyScraper,
    "hzxcets":       HzxcetsScraper,
    "nantong":       NantongScraper,
    "chnenergy":     ChnenergyScraper,
    "crecgec":       CrecrecScraper,
    "aecc":          AeccScraper,
    "powerchina":    PowerchinaScraper,
    "cdt-ec":        CdtEcScraper,
    "chng":          ChngScraper,
    "eavic":         EavicScraper,
    "ceesc":         CeescScraper,
    "snjcsup":       SnjcsupScraper,
    "xjsrm":         XjsrmScraper,
    "quanzhou":      QuanzhouScraper,
    "cnncecp":       CnncecpScraper,
    "sinochem":      SinochemScraper,
    "szecp":         SzecpScraper,
    "ec_jsgx":       EcJsgxScraper,
    "minmetals":     MinmetalsScraper,
}

__all__ = [
    "SCRAPER_REGISTRY",
    "BaseScraper",
    "SinopecScraper",
    "Trade365Scraper",
    "Cr95306Scraper",
    "SgccECP2Scraper",
    "ChdtpScraper",
    "ShggzyScraper",
    "ChangzhouScraper",
    "HuaianScraper",
    "NmgpowerScraper",
    "CairuiScraper",
    "CsgScraper",
    "XlzbScraper",
    "SgccEtpScraper",
    "YouzhicaiScraper",
    "BidizhaobiaoScraper",
    "CeecScraper",
    "DlzbScraper",
    "ChinatelecomScraper",
    "GemdaleScraper",
    "YuexiuScraper",
    "CyzbScraper",
    "ZbytbScraper",
    "BaohuabiddingScraper",
    "CgnpcScraper",
    "ShabiddingScraper",
    "FosunScraper",
    "CuecpScraper",
    "CtgScraper",
    "JxzcwScraper",
    "JxsggzyScraper",
    "HzxcetsScraper",
    "NantongScraper",
    "ChnenergyScraper",
    "CrecrecScraper",
    "AeccScraper",
    "PowerchinaScraper",
    "CdtEcScraper",
    "ChngScraper",
    "EavicScraper",
    "CeescScraper",
    "SnjcsupScraper",
    "XjsrmScraper",
    "QuanzhouScraper",
    "CnncecpScraper",
    "SinochemScraper",
    "SzecpScraper",
    "EcJsgxScraper",
    "MinmetalsScraper",
]
