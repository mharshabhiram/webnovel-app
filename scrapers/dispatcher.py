"""
Dispatcher: maps a URL to the correct scraper class.
Falls back to UniversalScraper for unrecognised sites.
"""
from urllib.parse import urlparse

from .wuxiaworld             import WuxiaworldScraper
from .lightnovelpub          import LightnovelPubScraper
from .novelbin               import NovelBinScraper
from .novelfull              import NovelFullScraper
from .novelcool              import NovelCoolScraper
from .fictionme              import FictionMeScraper
from .asianovel              import AsiaNovelScraper
from .empirenovel            import EmpireNovelScraper
from .novelnow               import NovelNowScraper
from .freewebnovel           import FreeWebNovelScraper
from .novelfire              import NovelFireScraper
from .lightnoveltranslations import LightNovelTranslationsScraper
from .mtlnovel               import MTLNovelScraper
from .allnovel               import AllNovelScraper
from .libread                import LibReadScraper
from .hiraethtranslation     import HiraethTranslationScraper
from .wuxiabox               import WuxiaBoxScraper
from .pawread                import PawReadScraper
from .readfrom               import ReadFromScraper
from .royalroad              import RoyalRoadScraper
from .novelsonline           import NovelsOnlineScraper
from .fanmtl                 import FanMTLScraper
from .ranovel                import RanovelScraper
from .primordialtranslation import PrimordialTranslationScraper
from .generic_wordpress      import WordPressScraper
from .universal              import UniversalScraper

SCRAPER_MAP = {
    # Original sites
    "wuxiaworld.site":             WuxiaworldScraper,
    "lightnovelpub.me":            LightnovelPubScraper,
    "novelbin.me":                 NovelBinScraper,
    "novelbin.com":                NovelBinScraper,
    "novelfull.net":               NovelFullScraper,
    "novelfull.com":               NovelFullScraper,
    "novelcool.com":               NovelCoolScraper,
    "fictionme.net":               FictionMeScraper,
    "empirenovel.com":             EmpireNovelScraper,
    "asianovel.net":               AsiaNovelScraper,
    "novelnow.com":                NovelNowScraper,
    # New sites
    "freewebnovel.com":            FreeWebNovelScraper,
    "novelfire.net":               NovelFireScraper,
    "lightnovelstranslations.com": LightNovelTranslationsScraper,
    "mtlnovel.me":                 MTLNovelScraper,
    "allnovel.ltd":                AllNovelScraper,
    "libread.com":                 LibReadScraper,
    "hiraethtranslation.com":      HiraethTranslationScraper,
    "wuxiabox.com":                WuxiaBoxScraper,
    "pawread.com":                 PawReadScraper,
    "readfrom.net":                ReadFromScraper,
    "royalroad.com":               RoyalRoadScraper,
    "novelsonline.org":            NovelsOnlineScraper,
    "fanmtl.com":                  FanMTLScraper,
    "ranovel.com":                 RanovelScraper,
    "primodialtranslation.com": PrimordialTranslationScraper,
}


def get_scraper(url: str):
    """Return the best scraper for the given URL."""
    host = urlparse(url).netloc.lower().lstrip("www.")

    # Exact match
    if host in SCRAPER_MAP:
        return SCRAPER_MAP[host]()

    # Suffix match (handles subdomains like m.royalroad.com)
    for key, cls in SCRAPER_MAP.items():
        if host.endswith(key):
            return cls()

    # WordPress-specific detection before full universal fallback
    # (cheap heuristic: check for wp-content in URL or try fetching)
    return UniversalScraper()
