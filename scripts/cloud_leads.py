#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub Actions 云端自动补客：公开搜索 -> 官网核验 -> 结构化入库 -> 重建页面 -> 推送。

零成本、免开机；只保留能在真实公开页面核验到的字段，不编造电话、邮箱或来源。
LLM（GitHub Models 免费额度）用于判断机构归属与提炼描述，失败时降级为规则抽取。
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "leads.json"
RUNS = ROOT / "data" / "runs.log.jsonl"
SEEDS = ROOT / "data" / "seed_sites.json"
TPL = ROOT / "scripts" / "build.py"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
MODELS_URL = "https://models.github.ai/inference/chat/completions"
MODELS_MODEL = "openai/gpt-4o-mini"

INDUSTRIES = [
    "家办公司", "财税公司", "出海注册公司", "创业园区（孵化器）", "保险经纪公司",
    "移民公司", "留学公司", "人力资源平台", "升学服务平台", "金融信托公司",
    "商业协会", "行业协会", "出海服务圈", "高校招商办", "银行客户经理", "金融贷款公司",
]
BAD_DOMAINS = (
    "baidu.com", "baike.", "zhihu.com", "douban.com", "xiaohongshu.com", "csdn.net",
    "weibo.com", "bilibili.com", "douyin.com", "youtube.com", "github.com", "wikipedia.org",
    "gov.cn", "edu.cn", "people.com.cn", "xinhuanet.com", "chinanews.com", "sina.com.cn", "sohu.com",
    "163.com", "qq.com", "bing.com", "google.com", "doubao.link", "qcc.com", "tianyancha.com",
    "aiqicha.baidu.com", "job.", "zhaopin.com", "liepin.com", "58.com", "ganji.com",
    "hanyuguoxue.com", "haiwainet.cn", "thepaper.cn", "ifeng.com", "cctv.com",
    "wiktionary.org", "cambridge.org", "iciba.com", "zdic.net", "hgcha.com", "youdao.com",
    "trip.com", "jtb.co.jp", "his-j.com", "arukikata.co.jp", "obunsha.co.jp", "minkou.jp",
    "benesse.ne.jp", "keinet.ne.jp", "cybo.com", "icourse163.org", "un.org", "toutiao.com",
    "36kr.com", "eastmoney.com", "shanghairanking.cn", "gaokao.cn", "eol.cn", "hao86.com",
    "qianzhan.com", "guanlixi.com", "stdaily.com", "mydrivers.com", "ithome.com",
    "51credit.com", "myzaker.com", "qg.net", "kuaidaili.com", "mayihttp.com", "shifter.io",
    "ztupic.com", "tizi.tools", "acfic.org.cn", "dictionary.", "news.", "www1.ccb.com",
)
BAD_TLDS = (".jp", ".kr", ".uk", ".de", ".fr", ".ru", ".io", ".ai", ".tv", ".me", ".edu", ".gov")
ORG_SUFFIXES = (
    "有限公司", "股份有限公司", "集团", "协会", "商会", "事务所", "中心", "研究院",
    "孵化器", "园区", "平台", "机构", "信托", "银行", "保险", "财税", "人力",
    "留学", "移民", "教育", "咨询", "服务", "资本", "财富", "科技", "产业园",
)

SEARCH_QUERIES = {
    "家办公司": ["家族办公室 公司 官网 电话", "家族办公室 服务 机构 联系"],
    "财税公司": ["代理记账 公司 官网 电话", "财税服务 有限公司 官网"],
    "出海注册公司": ["海外公司注册 代办 官网 电话", "离岸公司注册 机构 官网"],
    "创业园区（孵化器）": ["创业孵化器 官网 联系电话", "众创空间 官网 电话"],
    "保险经纪公司": ["保险经纪 有限公司 官网 电话", "保险经纪 公司 联系我们"],
    "移民公司": ["投资移民 中介 官网 电话", "移民咨询 有限公司 官网"],
    "留学公司": ["留学中介 机构 官网 电话", "留学咨询 有限公司 官网"],
    "人力资源平台": ["人力资源服务 有限公司 官网 电话", "人力资源公司 联系我们"],
    "升学服务平台": ["升学规划 机构 官网 电话", "高考志愿填报 公司 官网"],
    "金融信托公司": ["家族信托 信托公司 官网 电话", "信托 有限公司 联系我们"],
    "商业协会": ["商会 官网 联系电话", "商业协会 联系我们 官网"],
    "行业协会": ["行业协会 官网 联系电话", "协会 会员服务 官网 电话"],
    "出海服务圈": ["出海服务 公司 官网 电话", "跨境出海服务 有限公司 官网"],
    "高校招商办": ["大学科技园 招商 官网 电话", "高校 产业园 招商 联系方式"],
    "银行客户经理": ["银行 公司业务 客户经理 官网", "银行 对公业务 联系方式"],
    "金融贷款公司": ["小额贷款 有限公司 官网 电话", "融资担保 公司 官网 联系"],
}
PHONE_RE = re.compile(
    r"(?:4000?[- ]?\d{3}[- ]?\d{4}|800[- ]?\d{3}[- ]?\d{4}|0\d{2,3}[- ]?\d{3,4}[- ]?\d{4}|0\d{2,3}[- ]?\d{7,8})"
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
MOBILE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
TEL_EXCLUDE = ("营业执照", "备案号", " ICP ", "传真", "邮编")


def bj_now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))


def fetch(url, timeout=12, max_bytes=180000):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(max_bytes)
        ctype = r.headers.get("Content-Type", "")
        enc = "utf-8"
        m = re.search(r"charset=([\w-]+)", ctype, re.I)
        if m:
            enc = m.group(1)
        try:
            text = raw.decode(enc, "ignore")
        except LookupError:
            text = raw.decode("utf-8", "ignore")
        if text.count("\ufffd") > 40 and "charset=gb" not in text[:2000].lower():
            try:
                text = raw.decode("gb18030", "ignore")
            except Exception:
                pass
        return text, r.geturl()


def strip_tags(s):
    """保留块级换行，供逐行提取电话、邮箱与地址；此前压成单行会导致提取全失效。"""
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"</?(p|div|li|tr|br|h[1-6]|dt|dd|section|article|td|th)[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&nbsp;|&#160;", " ", s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def norm_name(s):
    s = re.sub(r"[\s（）()【】\[\]·・,，.。、\-—_]", "", str(s or ""))
    return s.lower()


def domain_of(url):
    try:
        h = urllib.parse.urlparse(url).netloc.lower()
        return h[4:] if h.startswith("www.") else h
    except Exception:
        return ""


def zh_ratio(s):
    s = str(s or "")
    if not s:
        return 0.0
    return sum(1 for ch in s if "\u4e00" <= ch <= "\u9fff") / len(s)


def is_cn_org_domain(d):
    """域名层面先挡掉外国站、词典工具站与明显非机构站。"""
    if not d or any(b in d for b in BAD_DOMAINS) or d.endswith(BAD_TLDS):
        return False
    return zh_ratio(d) == 0.0 or "xn--" in d


def existing_keys(leads):
    names, domains = set(), set()
    for r in leads:
        names.add(norm_name(r.get("公司名称", "")))
        d = domain_of(str(r.get("官网", "")).split("；")[0].split(";")[0].strip())
        if d:
            domains.add(d)
        for u in re.findall(r"https?://[^\s；;]+", str(r.get("资料来源", ""))):
            if domain_of(u):
                domains.add(domain_of(u))
    return names, domains


def _parse_bing(raw, max_items=8):
    out = []
    for item in re.findall(r'<li class="b_algo".*?</li>', raw, re.S)[:max_items]:
        m = re.search(r'<h2[^>]*>.*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', item, re.S)
        if not m:
            continue
        link = re.sub(r"&amp;", "&", m.group(1))
        title = strip_tags(m.group(2))
        p = re.search(r"<p[^>]*>(.*?)</p>", item, re.S)
        snippet = strip_tags(p.group(1)) if p else ""
        out.append((link, title, snippet))
    return out


def _parse_ddg(raw, max_items=8):
    import html as html_lib
    out = []
    for m in re.finditer(r'class="result__a"\s+href="([^"]+)"[^>]*>(.*?)</a>', raw, re.S):
        href = html_lib.unescape(m.group(1))
        if "uddg=" in href:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
            href = urllib.parse.unquote(qs.get("uddg", [href])[0])
        title = strip_tags(m.group(2))
        tail = raw[m.end():m.end() + 1500]
        sm = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', tail, re.S)
        snippet = strip_tags(sm.group(1)) if sm else ""
        out.append((href, title, snippet))
        if len(out) >= max_items:
            break
    return out


def _parse_rss(raw, max_items=8):
    import html as html_lib
    out = []
    for block in re.findall(r"<item>(.*?)</item>", raw, re.S)[:max_items]:
        t = re.search(r"<title>(.*?)</title>", block, re.S)
        l = re.search(r"<link>(.*?)</link>", block, re.S)
        d = re.search(r"<description>(.*?)</description>", block, re.S)
        if not (t and l):
            continue
        out.append((
            html_lib.unescape(l.group(1).strip()),
            strip_tags(html_lib.unescape(t.group(1))),
            strip_tags(html_lib.unescape(d.group(1))) if d else "",
        ))
    return out


def search_web(query, max_items=6):
    q = urllib.parse.quote(query)
    engines = [
        ("bing-rss", "https://www.bing.com/search?format=rss&q=" + q, _parse_rss),
        ("cn-bing-rss", "https://cn.bing.com/search?format=rss&q=" + q, _parse_rss),
        ("bing", "https://www.bing.com/search?q=" + q + "&setlang=zh-CN", _parse_bing),
        ("ddg", "https://html.duckduckgo.com/html/?q=" + q, _parse_ddg),
    ]
    for name, url, parser in engines:
        try:
            raw, _ = fetch(url, timeout=12)
            res = parser(raw)[:max_items]
            if res:
                return res
            t = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
            print(f"  [search empty] {name} {query[:16]} len={len(raw)} title={strip_tags(t.group(1))[:50] if t else '-'}")
        except Exception as e:
            print(f"  [search fail] {name}: {str(e)[:80]}")
    return []


SYNONYMS = {
    "家办公司": ["家族办公室", "家办"],
    "财税公司": ["财税", "代理记账", "税务筹划"],
    "出海注册公司": ["海外公司注册", "离岸公司", "出海注册"],
    "创业园区（孵化器）": ["孵化器", "创业园区", "众创空间"],
    "保险经纪公司": ["保险经纪", "保险代理"],
    "移民公司": ["移民", "身份规划", "出国定居"],
    "留学公司": ["留学", "出国留学", "留学中介"],
    "人力资源平台": ["人力资源", "猎头", "用工"],
    "升学服务平台": ["升学规划", "升学服务", "志愿填报"],
    "金融信托公司": ["信托", "家族信托"],
    "商业协会": ["商业协会", "商会"],
    "行业协会": ["行业协会", "协会"],
    "出海服务圈": ["出海服务", "跨境服务"],
    "高校招商办": ["招商", "产学研", "大学科技园"],
    "银行客户经理": ["银行", "客户经理", "对公业务"],
    "金融贷款公司": ["贷款", "融资", "小贷"],
}


def llm_judge(title, text, industry):
    """调用 GitHub Models 免费额度做归属判定与名称提炼；失败返回 None（不放行）。"""
    import os
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if not token:
        try:
            token = subprocess.check_output(["gh", "auth", "token"], text=True, timeout=5).strip()
        except Exception:
            return None
    if not token:
        return None
    prompt = (
        "你是中国大陆企业信息核验员，负责严格审核获客线索。判断下面的公开网页是否属于指定产业"
        "的真实中国大陆机构（不含港澳台），并输出严格 JSON（不要额外文字）："
        '{"ok":true/false,"name":"机构规范全称","industry":"16类之一或空",'
        '"products":"相关产品线简述","reason":"为何适合作为客源，20-50字",'
        '"entry":"建议触达入口，20字内"}。'
        "严格排除：字典、百科、小说、新闻资讯、论坛问答、汽车/房产/招聘/黄页站、政府门户、"
        "个人博客、与指定产业无关的企业，以及无法确认是真实机构官网的页面。"
        "只依据网页文本，不得编造任何电话、邮箱或地址。不确定或不属于时返回 ok:false。\n"
        f"指定产业：{industry}\n网页标题：{title}\n网页正文前 2500 字：{text[:2500]}"
    )
    try:
        data = json.dumps({
            "model": MODELS_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 320,
            "temperature": 0.1,
        }).encode("utf-8")
        req = urllib.request.Request(MODELS_URL, data=data, method="POST", headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urllib.request.urlopen(req, timeout=35) as r:
            body = r.read().decode("utf-8", "ignore").strip()
        if not body.startswith("{"):
            print("  [llm unavailable] 非 JSON 响应（缺 models:read 权限或占位响应）")
            return None
        obj = json.loads(body)
        content = obj["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", content, re.S)
        return json.loads(m.group(0)) if m else None
    except Exception as e:
        print("  [llm unavailable]", str(e)[:100])
        return None


def strict_rule_judge(title, text, industry):
    """Models 不可用时的严格规则闸门：中文机构实体 + 完整产业词 + 真实对公联系方式。"""
    if zh_ratio(title) < 0.3:
        return False
    words = [industry] + SYNONYMS.get(industry, [])
    if not any(w in title for w in words):
        return False
    if not any(w in text[:4000] for w in words):
        return False
    if any(b in title for b in ("什么是", "在线阅读", "字典", "百科", "排行榜", "怎么", "如何",
                                "新闻", "招聘", "小说", "汽车之家", "知乎", "贴吧", "问答",
                                "翻译", "组词", "意思", "拼音", "读音", "旅游", "攻略", "排名",
                                "解析", "指南", "推荐", "十大", "下载", "官网入口")):
        return False
    if not any(m in title for m in ORG_SUFFIXES):
        return False
    phone, email = extract_contacts(text)
    return bool(phone or email)


def extract_contacts(text):
    """从真实页面文本提取公开对公电话与商务邮箱，排除手机号与个人敏感号。"""
    phones, emails = [], []
    for line in text.split("\n"):
        line = line.strip()
        if not line or len(line) > 400 or any(x in line for x in TEL_EXCLUDE):
            continue
        for m in PHONE_RE.finditer(line):
            p = m.group(0).strip()
            digits = re.sub(r"\D", "", p)
            if p in phones or re.fullmatch(r"1[3-9]\d{9}", p):
                continue
            # 挡掉连续重复数字与备案号/许可证号：按区号位数严格校验总长
            if re.search(r"(\d)\1{5,}", digits):
                continue
            if digits.startswith(("400", "800")):
                if len(digits) != 10:
                    continue
            elif digits.startswith("0"):
                area = 3 if digits.startswith(("010", "02")) else 4
                if area + 7 != len(digits) and area + 8 != len(digits):
                    continue
            else:
                continue
            phones.append(p)
        for m in EMAIL_RE.finditer(line):
            e = m.group(0).strip().lower()
            if e.endswith((".png", ".jpg", ".gif", ".webp", ".js", ".css")):
                continue
            if any(b in e for b in ("example.com", "domain.com", "sentry.io", "wixpress.com")):
                continue
            if e not in emails:
                emails.append(e)
        if len(phones) >= 3 and len(emails) >= 3:
            break
    return " / ".join(phones[:3]), " / ".join(emails[:2])


CITY_REGION = {
    "华北": ["北京", "天津", "石家庄", "太原", "呼和浩特", "唐山"],
    "华东": ["上海", "杭州", "南京", "苏州", "无锡", "宁波", "济南", "青岛", "合肥", "福州", "厦门", "南昌", "常州", "徐州"],
    "华南": ["广州", "深圳", "珠海", "佛山", "东莞", "南宁", "海口", "中山", "惠州"],
    "华中": ["武汉", "长沙", "郑州", "南昌", "洛阳"],
    "西南": ["成都", "重庆", "昆明", "贵阳", "绵阳"],
    "西北": ["西安", "兰州", "银川", "乌鲁木齐", "西宁"],
    "东北": ["沈阳", "大连", "哈尔滨", "长春", "鞍山"],
}


def extract_location(text):
    """从真实页面文本保守提取城市、区域与地址；找不到一律留空。"""
    region, city = "", ""
    for reg, cities in CITY_REGION.items():
        for c in cities:
            if c in text[:6000]:
                region, city = reg, c
                break
        if city:
            break
    addr = ""
    if city:
        for line in text.split("\n"):
            line = line.strip()
            if city in line and any(k in line for k in ("路", "街", "大厦", "广场", "中心", "号", "层", "楼")):
                if 8 <= len(line) <= 90:
                    addr = line
                    break
    return region, city, addr


def clean_title_name(title):
    name = re.split(r"[-_|｜·—–:：]", title)[0].strip()
    name = re.sub(r"(官网|首页|官方网站|欢迎访问|^[欢欢]迎)", "", name).strip()
    return name[:40]


def verify_page(url, title, industry, trust_title=False):
    if not url.startswith("http"):
        return None
    d = domain_of(url)
    if not is_cn_org_domain(d):
        return None
    try:
        html, final_url = fetch(url, timeout=10)
    except Exception:
        return None
    text = strip_tags(html)
    if len(text) < 120:
        return None
    # 相关性预筛：标题或正文必须出现产业词或同义词，避免搜索引擎拆词噪声
    words = [industry] + SYNONYMS.get(industry, [])
    probe = title + " " + text[:3000]
    if not any(w in probe for w in words):
        return None
    if not trust_title and (zh_ratio(title) < 0.3 or not any(m in title for m in ORG_SUFFIXES)):
        return None
    # LLM 判定优先；服务不可用时走严格规则闸门，判定不通过一律拒绝
    info = llm_judge(title, text, industry)
    if info is None:
        if not strict_rule_judge(title, text, industry):
            return None
        info = {}
    elif info.get("ok") is not True:
        return None
    name = str(info.get("name") or clean_title_name(title)).strip()
    if len(name) < 4 or any(bad in name for bad in ("什么是", "在线阅读", "字典", "百科", "首页", "官网")):
        return None
    if not trust_title:
        # 搜索通道只接受真实机构名，拒绝网页标题/门户名
        if any(b in name for b in ("网站", "首页", "门户", "欢迎访问", "总行")):
            return None
        if not any(m in name for m in ORG_SUFFIXES):
            return None
    phone, email = extract_contacts(text)
    source_url = final_url
    if not phone and not email:
        parsed = urllib.parse.urlparse(final_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        for path in ("/contact.html", "/contact", "/contactus.html", "/about.html"):
            c_url = origin + path
            try:
                c_html, _ = fetch(c_url, timeout=7, max_bytes=80000)
                c_text = strip_tags(c_html)
                p2, e2 = extract_contacts(c_text)
                if p2 or e2:
                    phone, email = p2, e2
                    text = text + "\n" + c_text
                    source_url = final_url + "；" + c_url
                    break
            except Exception:
                continue
    # 二次硬闸：任何字段不得凭空写入，来源必须是实际抓到的网址
    if phone and not any(re.sub(r"[- ]", "", x) in re.sub(r"[- ]", "", text) for x in phone.split(" / ")):
        phone = ""
    if email and email.lower() not in text.lower():
        email = ""
    if MOBILE_RE.search(phone):
        phone = ""
    # 精准优先：没有公开对公联系方式的页面不入库
    if not phone and not email:
        return None
    region, city, addr = extract_location(text)
    return {
        "公司名称": name,
        "客户类型": (info or {}).get("industry") if (info or {}).get("industry") in INDUSTRIES else industry,
        "来源关键词": industry,
        "优先级": "中",
        "区域": region,
        "城市": city,
        "地址": addr,
        "官网": final_url,
        "电话": phone,
        "邮箱": email,
        "联系人": "",
        "职位": "",
        "相关产品线": (info or {}).get("products") or industry + "服务",
        "匹配理由": (info or {}).get("reason") or "官网公开信息可核实，属" + industry + "类服务商",
        "建议触达入口": (info or {}).get("entry") or (phone or email or final_url),
        "资料来源": source_url,
        "跟进状态": "待触达",
        "收录日期": bj_now().strftime("%Y-%m-%d"),
    }


def pick_industries(run, leads):
    # 优先补当前库中数量少的类别，两档各覆盖 8 类，合起来覆盖全 16 类
    counts = {i: 0 for i in INDUSTRIES}
    for r in leads:
        t = r.get("客户类型")
        if t in counts:
            counts[t] += 1
    ordered = sorted(INDUSTRIES, key=lambda x: (counts[x], INDUSTRIES.index(x)))
    return ordered[:8] if run == 1 else ordered[8:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=int, choices=[1, 2], default=None)
    ap.add_argument("--limit", type=int, default=10, help="本档最多新增条数")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    now = bj_now()
    today = now.strftime("%Y-%m-%d")
    run = args.run or (1 if now.hour < 11 else 2)

    runs = [json.loads(l) for l in RUNS.read_text(encoding="utf-8").splitlines() if l.strip()] if RUNS.exists() else []
    if any(r.get("date") == today and r.get("run") == run for r in runs):
        print(f"SKIP 幂等守卫：{today} run={run} 已存在")
        return 0

    leads = json.loads(DATA.read_text(encoding="utf-8"))
    names, domains = existing_keys(leads)
    targets = pick_industries(run, leads)
    added = []
    seen_urls = set()

    # 通道 A：已核验官网种子池，保证每档稳定产出真实机构（不依赖搜索引擎排名）
    seeds = []
    if SEEDS.exists():
        try:
            seeds = json.loads(SEEDS.read_text(encoding="utf-8"))
        except Exception:
            seeds = []
    for s in seeds:
        if len(added) >= args.limit:
            break
        ind = s.get("客户类型")
        url = str(s.get("官网") or "").strip()
        sname = str(s.get("公司名称") or "").strip()
        if ind not in targets or not url or not sname:
            continue
        if norm_name(sname) in names or domain_of(url) in domains:
            continue
        rec = verify_page(url, sname, ind, trust_title=True)
        if not rec:
            continue
        if norm_name(rec["公司名称"]) in names or domain_of(rec["官网"]) in domains:
            continue
        names.add(norm_name(rec["公司名称"]))
        domains.add(domain_of(rec["官网"]))
        added.append(rec)
        print(f"  + [seed] {rec['公司名称']} | {rec['客户类型']} | {rec['电话'] or '-'} | {rec['邮箱'] or '-'}")

    # 通道 B：公开搜索发现新官网（银行客户经理需具体支行/经理，跳过总行门户页）
    for ind in targets:
        if len(added) >= args.limit:
            break
        if ind == "银行客户经理":
            continue
        queries = SEARCH_QUERIES.get(ind, [f"{ind} 官网 电话"])
        for q in queries:
            if len(added) >= args.limit:
                break
            try:
                results = search_web(q, max_items=6)
            except Exception as e:
                print(f"  [search fail] {q}: {str(e)[:80]}")
                continue
            for url, title, snippet in results:
                if len(added) >= args.limit:
                    break
                d = domain_of(url)
                if not is_cn_org_domain(d) or d in domains or d in seen_urls:
                    continue
                if zh_ratio(title) < 0.3:
                    continue
                seen_urls.add(d)
                print(f"  [cand] {ind} | {title[:36]} | {d}")
                rec = verify_page(url, title, ind)
                if not rec:
                    continue
                if norm_name(rec["公司名称"]) in names or domain_of(rec["官网"]) in domains:
                    continue
                names.add(norm_name(rec["公司名称"]))
                domains.add(domain_of(rec["官网"]))
                added.append(rec)
                print(f"  + {rec['公司名称']} | {rec['客户类型']} | {rec['电话'] or '-'} | {rec['邮箱'] or '-'}")

    print(f"RESULT run={run} added={len(added)} total={len(leads)+len(added)} industries={targets}")
    if args.dry_run:
        print("DRY-RUN 不写入")
        for r in added:
            print(json.dumps(r, ensure_ascii=False))
        return 0

    if added:
        leads.extend(added)
        DATA.write_text(json.dumps(leads, ensure_ascii=False, indent=2), encoding="utf-8")
        run_rec = {
            "date": today, "run": run, "added": len(added), "total": len(leads),
            "industries": sorted(set(r["客户类型"] for r in added)),
            "note": "GitHub Actions 云端自动补客：公开检索 + 官网核验，字段均来自真实页面或留空",
        }
        with RUNS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(run_rec, ensure_ascii=False) + "\n")
        subprocess.check_call([sys.executable, str(TPL)], cwd=str(ROOT))
        subprocess.check_call(["git", "add", "-A"], cwd=str(ROOT))
        msg = f"auto: 云端补客 {len(added)} 条（{today} run={run}）"
        subprocess.check_call(["git", "commit", "-q", "-m", msg], cwd=str(ROOT))
        subprocess.check_call(["git", "push", "origin", "HEAD"], cwd=str(ROOT))
        print("PUBLISHED", msg)
    else:
        run_rec = {
            "date": today, "run": run, "added": 0, "total": len(leads),
            "industries": [], "note": "GitHub Actions 云端补客：本档无通过官网核验的新增",
        }
        with RUNS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(run_rec, ensure_ascii=False) + "\n")
        subprocess.check_call(["git", "add", "data/runs.log.jsonl"], cwd=str(ROOT))
        subprocess.check_call(["git", "commit", "-q", "-m", f"auto: 云端补客台账 {today} run={run}（0 新增）"], cwd=str(ROOT))
        subprocess.check_call(["git", "push", "origin", "HEAD"], cwd=str(ROOT))
        print("PUBLISHED 台账（0 新增）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
