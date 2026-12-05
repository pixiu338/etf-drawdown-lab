#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ETF 回撤研究工具 v3 —— 指数事件库 + 预注册二维条件表 + ETF 执行验证
================================================================

版本演进
  v1  单只 ETF 六维回撤统计（回撤分布/恢复/溃疡/卡玛/MAE/对大盘）
  v2  指数事件库 + 分类汇总 + ZigZag 事件切分 + 市场级聚类 + ETF 执行验证层
  v3  预注册二维条件表：市场状态(沪深300水下档 M0/M1/M2) × 资产自身回撤档(Y0~Y3)
      → 固定持有期前瞻收益，样本外方向检验，多重比较防线
  v3.1 统计修正（评审反馈）：
      - 合并规则加 absorbed 拦截，杜绝 M1+/Y2+ 双重计入
      - 前瞻收益与超额按日期对齐基准（原下标偏移在两边日历不一致时失真）
      - 训练样本按『到期日≤TRAIN_END』防泄漏（原起点切分让 250 日窗口伸进检验期）
      - 次日入场（信号日收盘确认，次收入场），更贴近可执行性
      - 段数按类别内合并日期计数（原按资产×段，同轮熊市被多资产重复计段）
      - 轮数只计样本≥EV_MIN_DAYS 的轮；可信判定按各窗口分别计算
      - 跨境/商品不再使用沪深300 的事件轮与超额，轮按自然年
      - M0×Y3 特性格同样做可信判定；红利类超额标注股息口径偏差
      - 资产序列前 WARMUP_DAYS 个交易日不进样本（起点期水下偏浅）
      - 预注册参数指纹（md5）写入报告并存档，跨运行自动检测变更
  v3.2 轮口径修正（评审反馈二）：
      - 轮=市场周期（事件 k 峰值→下一事件峰值），熊市后的反弹期归入同轮，
        杜绝"事件窗口外记年轮"造成的 n_ev 虚高与 M0/M1M2 结构性不对称
      - 同号判据由二值改为同号比例（分母剔除中位恰为 0 的轮），采纳线 80%
      - 超额基准日缺失回退最近基准日（≤7 自然日）；输出超额有效样本数
  v3.3 观测单位修正（评审反馈三）：cell_stats 内先按日期聚合——同日多资产取中位，
      med/win/q25/n/轮内天数全部基于日级观测（此前同日多资产被当独立观测，宽基 2008
      同日 4 资产同格会算 4 条，中位数与胜率被虚增）。
  v3.4 采纳闸门（评审反馈四）：
      - 采纳候选增加：训/检日级样本各 ≥CAND_MIN_N(60)；超额中位与收益中位同号
      - 候选表展示训/检样本数；被闸门拦截的"接近候选"单列以便人工复核
  v3.5 冻结（评审反馈五）：删除已无逻辑引用的 MIN_EV_YR（指纹最后一次变更）；
      清理候选渲染残留行；build_cell_entries 输出循环补注释；版本号统一 v3.5。
      **本版为规则冻结版：此后不再改统计逻辑，只追加数据定期复跑。**

方法论要点
  一、指数做事件库，ETF 做执行验证。指数含成分"自我净化"，规律偏乐观需保守解读。
  二、先分类再汇总：宽基/红利低波(择时规律) · 行业主题(风险预算) · 跨境/商品(一维)。
  三、事件切分用 ZigZag 反转确认而非"收复前高"（沪深300 自2007未收复，收复口径
      会把 2008/2015/2018/2021/2024 吞并成一个事件）。
  四、样本独立性：深回撤聚集于少数市场级事件，一切以段数/轮数为准，天数仅陈列。
  五、"直到修复"口径有生存偏差，仅作辅助。

避坑须知
  * 复权：ETF 前复权 + 拆分/合并自动检测修复；指数为官方收盘（价格指数）。
  * 幸存者偏差（ETF版 & 指数选择性发布），主题类结论单独标注偏乐观。
  * 历史最大回撤只是已发生的下限，不是未来上限。
  * 红利类超额含 -2~3%/年股息口径偏差（价格指数对价格指数）。

数据源（自动容错）
  * 指数主源：中证官网 csindex（2005起，含历史PE）｜备源：腾讯 ifzq（交易所指数）
  * ETF 行情：akshare → 东财多CDN → 腾讯 fqkline
  * 净值/规模：天天基金 pingzhongdata（括号配平扫描器解析嵌套JS）
  * 跨境/商品：无公开指数源 → 基金累计净值代指（等价全收益，免疫拆分分红）

用法
  python main.py                     # 跑内置 20 只标的池
  python main.py 159613 515880       # 只跑指定 ETF
  python main.py --no-cache          # 忽略当日缓存

产出（脚本目录 out/）
  ETF回撤研究报告.md     完整报告（样本分布表在前、收益表在后）
  回撤研究汇总.csv       指数层+执行层宽表（utf-8-sig）
  二维格子明细.csv       类别×状态×档×窗口的全部统计（含按窗口可信判定）
  条件样本明细.csv       逐日 X/Y 档/轮/段/三窗口收益与超额/训练期标记
  回撤事件_{code}.csv    指数层回撤事件明细（市场级/品种特有标签、峰值PE分位）
  预注册指纹.json        预注册参数+md5 指纹（跨运行变更检测）
"""

import argparse
import bisect
import csv
import json
import math
import os
import re
import statistics as st
import sys
import time
import urllib.request
from collections import OrderedDict, namedtuple
from datetime import date

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, "cache")
OUT_DIR = os.path.join(HERE, "out")

THRESH = 0.15                      # 市场级事件：基准回撤深度阈值
ASSET_REV = 0.10                   # 资产事件切分：10% 反转确认
BENCH_REV = 0.15                   # 基准事件切分：15% 反转确认
FWD_HORIZONS = [60, 120, 250]      # 固定持有期（交易日）
DD_BINS = [10, 15, 20, 30, 40, 50]
BUCKETS = [(-40, "≤-40%"), (-30, "-40~-30%"), (-20, "-30~-20%"),
           (-10, "-20~-10%"), (-5, "-10~-5%"), (0, "回撤<5%")]
BENCH_INDEX = dict(src="cs", code="000300", name="沪深300")

# ---------------- v3 预注册配置（在看任何结果之前定死，不得事后调整） ----------------
# X 维：市场状态 = 沪深300 当日收盘水下深度（历史前高只用当日及之前数据，无前视）。
#       水下深度 ≠ ZigZag 事件：不关心反转是否确认，收盘即可实时观测。
X_TH_M1, X_TH_M2 = 0.10, 0.20      # dd≤-10% → M1；dd≤-20% → M2；否则 M0
# Y 维：资产自身回撤档（资产指数当日水下深度）
Y_TH = [0.05, 0.15, 0.30]          # ≤-5% → Y1；≤-15% → Y2；≤-30% → Y3；否则 Y0
SEG_GAP = 20                        # 同格中断超过 20 个交易日 → 记为新段
MIN_SEG = 8                         # 可信门槛（段）：按类别内合并日期后计数
MIN_EV = 4                          # 可信门槛（轮）：市场周期轮 ≥4
                                     # （v3.2 起 E/Y 双门槛废止：轮统一为市场周期，
                                     #   MIN_EV_YR 已删除；跨境/商品年轮模式仅以段数判定）
EV_MIN_DAYS = 10                    # 计入 n_ev 的轮，其样本天数须 ≥10
EX_SAME_MIN = 0.80                  # 各轮同号比例的采纳下限（报告同时给出比例本身）
CAND_MIN_N = 60                     # 采纳候选的训/检最低日级样本数（任一期不足即不采纳）
CAND_EX_ALIGNED = 1                 # 采纳候选要求超额中位与收益中位同号（防"靠大盘涨"的格）
BENCH_LAG_MAX = 7                   # 超额基准日缺失时向前回退的最大自然日数
WARMUP_DAYS = 120                   # 资产序列起点前 N 个交易日不进样本（起点期 dd 偏浅）
ENTRY_LAG = 1                       # 信号日收盘确认，次日收盘入场
TRAIN_END = "2016-12-31"            # 2005~2016 生成统计；2017 起仅做样本外检验
                                     # 防泄漏：训练样本要求 入场+h 个交易日 也落在 TRAIN_END 前
ZZ_SENS = [0.12, 0.15, 0.20]        # ZigZag 阈值敏感性对照（只数事件数，不看收益）
PE_MIN_HIST = 250                    # PE 分位的最短历史门槛（累计样本不足不出分位）
PRE_PARAMS = dict(                  # 预注册参数指纹：写入报告并存档，变更即警告
    X_M1=X_TH_M1, X_M2=X_TH_M2, Y=Y_TH, SEG_GAP=SEG_GAP,
    MIN_SEG=MIN_SEG, MIN_EV=MIN_EV,
    EV_MIN_DAYS=EV_MIN_DAYS, WARMUP=WARMUP_DAYS, ENTRY_LAG=ENTRY_LAG,
    EX_SAME_MIN=EX_SAME_MIN, BENCH_LAG_MAX=BENCH_LAG_MAX,
    CAND_MIN_N=CAND_MIN_N, CAND_EX_ALIGNED=CAND_EX_ALIGNED,
    CYCLE_ROUNDS=1,               # v3.2: 轮=市场周期(峰值k→峰值k+1)，反弹期归入同轮
    DAILY_COLLAPSE=1,             # v3.3: 观测单位=日期，同日多资产取中位（杜绝跨资产同日重复计样）
    TRAIN_END=TRAIN_END, FWD=FWD_HORIZONS, THRESH=THRESH,
    ASSET_REV=ASSET_REV, BENCH_REV=BENCH_REV, BENCH=BENCH_INDEX["code"])
# 合并规则（预写死）：不可信格先并 Y2+Y3（同 M）；再不行并 M1+M2（同 Y）；
# 只沿"更深"方向合并；M0×Y3 为结构性"品种特有下跌"，永不并入其他格子。
# 样本期处理：60/120/250 各按自身窗口截断（窗口未走完的样本不进该窗口统计）；
# 结论采纳标准：训练/检验两期同号 + n_ev 足够 + 方向与逻辑一致，三者缺一即视为噪音。

# ------------------------------------------------------------------ 标的池
# idx: (市场前缀, 指数代码, 指数名)；idx_src: cs=中证官网(带PE) / tx=腾讯备源 / self=ETF价格代指
POOL = [
    # 宽基
    dict(code="510300", name="沪深300ETF华泰柏瑞", cat="宽基", idx=("", "000300", "沪深300"), idx_src="cs", note=""),
    dict(code="510500", name="中证500ETF南方", cat="宽基", idx=("", "000905", "中证500"), idx_src="cs", note=""),
    dict(code="512100", name="中证1000ETF南方", cat="宽基", idx=("", "000852", "中证1000"), idx_src="cs", note="小盘高波动，回撤天然更大"),
    dict(code="588000", name="科创50ETF华夏", cat="宽基", idx=("", "000688", "科创50"), idx_src="cs", note="跟踪±20%涨跌幅品种，需更大风控余量"),
    dict(code="159915", name="创业板ETF易方达", cat="宽基", idx=("sz", "399006", "创业板指"), idx_src="tx", note="跟踪±20%涨跌幅品种"),
    # 红利/低波
    dict(code="510880", name="红利ETF华泰柏瑞", cat="红利低波", idx=("sh", "000015", "上证红利"), idx_src="cs", note="价格指数低估ETF真实收益(股息)，建议全收益复核"),
    dict(code="512890", name="红利低波ETF华泰柏瑞", cat="红利低波", idx=("", "H30269", "中证红利低波"), idx_src="cs", note="价格指数口径同上"),
    dict(code="563020", name="红利低波ETF易方达", cat="红利低波", idx=("", "H30269", "中证红利低波"), idx_src="cs", note="与512890同指数，用于同指数多ETF选择对比"),
    # 行业/主题
    dict(code="512480", name="半导体ETF国联安", cat="行业主题", idx=("", "H30184", "中证全指半导体"), idx_src="cs", note="指数成分自我净化，规律偏乐观"),
    dict(code="515880", name="通信ETF国泰", cat="行业主题", idx=("", "931160", "中证全指通信设备"), idx_src="cs", note="光模块权重>50%，单赛道集中度高"),
    dict(code="512880", name="证券ETF国泰", cat="行业主题", idx=("", "399975", "中证全指证券公司"), idx_src="cs", note="高β，市场级事件中的回撤放大器"),
    dict(code="512690", name="酒ETF鹏华", cat="行业主题", idx=("sz", "399987", "中证酒"), idx_src="cs", note="长期赛道衰退不回来的风险样本"),
    dict(code="512660", name="军工ETF国泰", cat="行业主题", idx=("sz", "399967", "中证军工"), idx_src="cs", note="主题情绪弹性大"),
    dict(code="512800", name="银行ETF华宝", cat="行业主题", idx=("sz", "399986", "中证银行"), idx_src="cs", note="低估值高股息，回撤结构更接近红利类"),
    dict(code="512010", name="医药ETF易方达", cat="行业主题", idx=("", "000913", "沪深300医药卫生"), idx_src="cs", note="长期赛道衰退不回来的风险样本"),
    dict(code="159613", name="信息安全ETF嘉实", cat="行业主题", idx=("sz", "399994", "中证信息安全主题"), idx_src="cs", note="迷你ETF(规模约1亿)，存在清盘与流动性风险"),
    # 跨境/QDII
    dict(code="513100", name="纳指ETF国泰", cat="跨境QDII", idx=None, idx_src="self", note="T+0品种，存在持续性溢价与额度限制风险；无公开指数源，用ETF价格代指"),
    dict(code="513500", name="标普500ETF博时", cat="跨境QDII", idx=None, idx_src="self", note="T+0品种，溢价与额度限制风险；用ETF价格代指"),
    dict(code="513050", name="中概互联网ETF易方达", cat="跨境QDII", idx=("", "H30533", "中证海外中国互联网50"), idx_src="cs", note="T+0品种，历史溢价极端(2021年超20%)，规律常被溢价吞掉"),
    # 商品
    dict(code="518880", name="黄金ETF华安", cat="商品", idx=None, idx_src="self", note="T+0品种；与股票低相关，对冲视角；无PE，估值档位不适用"),
]


def exe_note(cat):
    """类别 -> 交易制度提示（T+1 / T+0 溢价风险）。"""
    return {"宽基": "T+1", "红利低波": "T+1", "行业主题": "T+1",
            "跨境QDII": "T+0(溢价风险)", "商品": "T+0(溢价风险)"}.get(cat, "")


DailyBar = namedtuple("DailyBar", "date open close high low volume amount")


def http_get(url, retries=3, timeout=15, decode="utf-8", headers=None):
    """带退避重试的 GET：UA 伪装浏览器，返回响应文本（默认 utf-8）。"""
    hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    if headers:
        hdr.update(headers)
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=hdr)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode(decode, errors="replace")
        except Exception as e:
            last = e
            time.sleep(1.0 + i)
    raise RuntimeError("HTTP失败 %s (%s)" % (url[:90], last))


def _cache_ok(fp):
    """缓存文件是否为今天生成（按 mtime 判定，隔日失效自动重抓）。"""
    return (os.path.exists(fp) and
            date.fromtimestamp(os.path.getmtime(fp)).isoformat() == date.today().isoformat())


# ------------------------------------------------------------------ 指数数据层
def _is_trading_day(dstr):
    """粗判周一~周五为交易日（仅用于过滤官网返回里的周末占位行）。"""
    y, m, dd = int(dstr[:4]), int(dstr[5:7]), int(dstr[8:10])
    return date(y, m, dd).weekday() < 5


def fetch_index_cs(code, start="20050101"):
    """中证指数官网 index-perf：全历史日K + 历史PE(peg)。返回 (dates, closes, pes, meta)"""
    fp = os.path.join(CACHE_DIR, "idxcs_%s_%s.csv" % (code, start))
    if _cache_ok(fp):
        allrows = list(csv.reader(open(fp, encoding="utf-8")))
        meta = json.loads(allrows[0][3]) if len(allrows[0]) > 3 and allrows[0][3] else {}
        rows = [r for r in allrows[1:] if len(r) >= 2 and _is_trading_day(r[0])]
        try:
            rows = [r for r in rows if float(r[1]) > 0]
        except ValueError:
            rows = []
        if len(rows) > 60:
            ds = [r[0] for r in rows]
            cs = [float(r[1]) for r in rows]
            ps = [float(r[2]) if len(r) > 2 and r[2] not in ("", "None") else None for r in rows]
            return ds, cs, ps, meta
    url = ("https://www.csindex.com.cn/csindex-home/perf/index-perf?"
           "indexCode=%s&startDate=%s&endDate=%s") % (code, start, date.today().strftime("%Y%m%d"))
    try:
        j = json.loads(http_get(url, retries=5, timeout=25,
                                headers={"Referer": "https://www.csindex.com.cn/"}))
    except Exception:
        time.sleep(4)
        try:  # 二次尝试（官网对部分代码间歇性慢）
            j = json.loads(http_get(url, retries=5, timeout=30,
                                    headers={"Referer": "https://www.csindex.com.cn/"}))
        except Exception:
            return [], [], [], {"name": ""}   # 失败不中断，由 load_index 降级
    arr = j.get("data") or []
    out, meta = [], {"name": ""}
    for r in arr:
        try:
            cl = float(r.get("close"))
        except (TypeError, ValueError):
            continue
        d = "%s-%s-%s" % (r["tradeDate"][:4], r["tradeDate"][4:6], r["tradeDate"][6:8])
        if not _is_trading_day(d) or cl <= 0:
            continue
        pe = r.get("peg")
        out.append((d, cl, float(pe) if pe not in (None, "", "None") else None))
        meta["name"] = r.get("indexNameCnAll") or r.get("indexNameCn") or ""
    if not out:
        return [], [], [], meta
    ds = [x[0] for x in out]
    cs = [x[1] for x in out]
    ps = [x[2] for x in out]
    with open(fp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "close", "pe", json.dumps(meta, ensure_ascii=False)])
        w.writerows([[d, c, "" if p is None else p] for d, c, p in out])
    time.sleep(0.6)
    return ds, cs, ps, meta


def fetch_index_tx(mkt, code, start="20100101"):
    """腾讯旧版K线（交易所指数）按年分段。mkt in ('sh','sz')"""
    sym = mkt + code
    fp = os.path.join(CACHE_DIR, "idxtx_%s_%s.csv" % (sym, start))
    if _cache_ok(fp):
        rows = list(csv.reader(open(fp, encoding="utf-8")))
        if len(rows) > 60:
            return [r[0] for r in rows[1:]], [float(r[1]) for r in rows[1:]]
    y0 = max(int(start[:4]), 2005)
    merged = {}
    for y in range(y0, date.today().year + 1):
        url = ("https://ifzq.gtimg.cn/appstock/app/kline/kline?"
               "param=%s,day,%d-01-01,%d-12-31,640") % (sym, y, y)
        try:
            j = json.loads(http_get(url, retries=2))
            arr = (j.get("data") or {}).get(sym, {}).get("day") or []
        except Exception:
            arr = []
        for a in arr:
            merged[a[0]] = float(a[2])
        time.sleep(0.3)
    items = sorted(merged.items())
    if not items:
        return [], []
    with open(fp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "close"])
        w.writerows(items)
    return [k for k, _ in items], [v for _, v in items]


# ------------------------------------------------------------------ ETF 数据层
EAST_CDNS = ["push2his.eastmoney.com", "68.push2his.eastmoney.com", "33.push2his.eastmoney.com"]


def em_secid(code):
    """东财 secid：沪市(5/6开头)前缀 1，深市(0/1/3开头)前缀 0。"""
    return ("1." if code[0] in "56" else "0.") + code


def tx_symbol(code):
    """腾讯代码：sh+代码 或 sz+代码。"""
    return ("sh" if code[0] in "56" else "sz") + code


def fetch_etf_em(code, start):
    """东财 K线（fqt=1 前复权），多 CDN 域名轮试规避限流；失败返回空列表。"""
    for host in EAST_CDNS:
        try:
            url = ("https://%s/api/qt/stock/kline/get?secid=%s"
                   "&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"
                   "&klt=101&fqt=1&beg=%s&end=20500101") % (host, em_secid(code), start)
            data = json.loads(http_get(url, retries=1)).get("data") or {}
            bars = []
            for line in data.get("klines") or []:
                p = line.split(",")
                bars.append(DailyBar(p[0], float(p[1]), float(p[2]), float(p[3]),
                                     float(p[4]), float(p[5]), float(p[6])))
            if bars:
                return bars
        except Exception:
            continue
    return []


def fetch_etf_tx(code, start, probe_year=None):
    """腾讯取数：优先 fqkline(qfq前复权)；若该代码不支持 fq（如部分分红拆分过的基金，
    返回501），退回老 kline 接口（不复权，由上层用累计净值修正）。返回 (bars, adjusted)"""
    sym = tx_symbol(code)
    y0 = max(int(start[:4]), 2005)
    this_year = date.today().year
    adjusted = True
    # 探针：当年数据用 fqkline 试一次
    probe_fail = True
    try:
        u = ("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?"
             "param=%s,day,%d-01-01,%d-12-31,640,qfq") % (sym, this_year, this_year)
        j = json.loads(http_get(u, retries=1))
        node = (j.get("data") or {}).get(sym) or {}
        if (node.get("qfqday") or node.get("day")):
            probe_fail = False
    except Exception:
        probe_fail = True
    merged = {}
    if not probe_fail:
        for y in range(y0, this_year + 1):
            url = ("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?"
                   "param=%s,day,%d-01-01,%d-12-31,640,qfq") % (sym, y, y)
            try:
                j = json.loads(http_get(url, retries=2))
                node = (j.get("data") or {}).get(sym) or {}
                arr = node.get("qfqday") or node.get("day") or []
            except Exception:
                arr = []
            for a in arr:
                o_, c_, v_ = float(a[1]), float(a[2]), float(a[5])
                merged[a[0]] = DailyBar(a[0], o_, c_, float(a[3]), float(a[4]), v_, round(v_ * 100 * c_, 2))
            time.sleep(0.3)
    else:
        adjusted = False
        for y in range(y0, this_year + 1):
            url = ("https://ifzq.gtimg.cn/appstock/app/kline/kline?"
                   "param=%s,day,%d-01-01,%d-12-31,640") % (sym, y, y)
            try:
                j = json.loads(http_get(url, retries=2))
                arr = ((j.get("data") or {}).get(sym) or {}).get("day") or []
            except Exception:
                arr = []
            for a in arr:
                o_, c_, v_ = float(a[1]), float(a[2]), float(a[5])
                merged[a[0]] = DailyBar(a[0], o_, c_, float(a[3]), float(a[4]), v_, round(v_ * 100 * c_, 2))
            time.sleep(0.3)
    return [merged[k] for k in sorted(merged)], adjusted


def fix_splits(bars):
    """检测并修复份额拆分/合并：境内 ETF 涨跌停±10%/±20%，
    单日跌幅 < -25% 只可能是拆分；单日涨幅 > +80% 只可能是份额合并。
    从后向前累积系数向前复权。返回 (fixed_bars, splits)"""
    if len(bars) < 3:
        return bars, []
    closes = [b.close for b in bars]
    n = len(bars)
    factor = 1.0
    splits = []
    out = [None] * n
    out[n - 1] = bars[-1]
    for i in range(n - 2, -1, -1):
        mark = None
        if closes[i] > 0:
            r = closes[i + 1] / closes[i] - 1
            if r < -0.25:
                mark = round(closes[i] / closes[i + 1], 3)      # 拆分，如1拆2
            elif r > 0.80:
                mark = round(closes[i + 1] / closes[i], 3)      # 合并，如4并1
        if mark is not None:
            factor *= closes[i + 1] / closes[i]     # 统一：旧价格乘当日比值对齐新价格
            splits.append((bars[i + 1].date, mark))
        b = bars[i]
        if factor == 1.0:
            out[i] = b
        else:
            out[i] = DailyBar(b.date, b.open * factor, b.close * factor,
                              b.high * factor, b.low * factor, b.volume, b.amount)
    return out, splits[::-1]


def fetch_etf_akshare(code, start):
    """akshare 优先源（装有则用）；未安装/异常返回空列表，交由东财/腾讯兜底。"""
    try:
        import akshare as ak
    except ImportError:
        return []
    try:
        df = ak.fund_etf_hist_em(symbol=code, period="daily",
                                 start_date=start, end_date="20991231", adjust="qfq")
        return [DailyBar(str(r["日期"]), float(r["开盘"]), float(r["收盘"]), float(r["最高"]),
                         float(r["最低"]), float(r["成交量"]), float(r["成交额"]))
                for _, r in df.iterrows()]
    except Exception:
        return []


def load_etf(code, start, use_cache=True):
    """返回 (bars, src, adjusted)。缓存名含起始日，避免不同 start 复用错误数据。"""
    fp = os.path.join(CACHE_DIR, "%s_%s.csv" % (code, start))
    fpm = os.path.join(CACHE_DIR, "%s_%s.meta.json" % (code, start))
    def _meta():
        try:
            return json.load(open(fpm, encoding="utf-8"))
        except Exception:
            return {}
    if use_cache and _cache_ok(fp):
        rows = list(csv.reader(open(fp, encoding="utf-8")))
        meta = _meta()
        if len(rows) > 60 and meta.get("fixver") == 3:
            bars = [DailyBar(r[0], *[float(x) for x in r[1:]]) for r in rows[1:] if len(r) >= 7]
            if bars:
                return bars, "当日缓存", meta.get("adjusted", True)
    bars = fetch_etf_akshare(code, start)
    src, adjusted = "akshare(前复权)", True
    if not bars:
        bars = fetch_etf_em(code, start)
        src, adjusted = "东财(前复权)", True
    if not bars:
        bars, adjusted = fetch_etf_tx(code, start)
        src = "腾讯(前复权)" if adjusted else "腾讯(不复权)"
    if not bars:
        raise RuntimeError("%s 行情获取失败(akshare/东财/腾讯)" % code)
    # 拆分自动复权（腾讯/东财都可能漏复权份额拆分）
    bars, splits = fix_splits(bars)
    with open(fp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "open", "close", "high", "low", "volume", "amount"])
        w.writerows(bars)
    json.dump({"adjusted": adjusted, "src": src, "date": date.today().isoformat(),
               "splits": splits, "fixver": 3},
              open(fpm, "w", encoding="utf-8"), ensure_ascii=False)
    return bars, src, adjusted


def _extract_json_var(s, key):
    """从 pingzhongdata js 中提取变量值：括号配平扫描，比正则可靠
    （正则会被嵌套的 } ] 截断）"""
    m = re.search(re.escape(key) + r"\s*=\s*", s)
    if not m:
        return None
    st = m.end()
    depth, started = 0, False
    for p in range(st, len(s)):
        ch = s[p]
        if ch in "[{":
            depth += 1
            started = True
        elif ch in "]}":
            depth -= 1
            if started and depth == 0:
                try:
                    return json.loads(s[st:p + 1])
                except Exception:
                    return None
        elif ch == ";" and started:
            return None
    return None


def _find_categories(node):
    """在嵌套结构中递归查找含 categories 的 dict"""
    if isinstance(node, dict):
        if "categories" in node:
            return node
        for v in node.values():
            r = _find_categories(v)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = _find_categories(v)
            if r is not None:
                return r
    return None


def fetch_fund_meta(code):
    """天天基金 pingzhongdata：单位净值全史 + 累计净值全史 + 季度规模。含当日缓存。"""
    fp = os.path.join(CACHE_DIR, "fundmeta_%s.json" % code)
    if _cache_ok(fp):
        try:
            m = json.load(open(fp, encoding="utf-8"))
            if m.get("nav") and "acnav" in m and m.get("fixver") == 5:
                return m
        except Exception:
            pass
    try:
        s = http_get("https://fund.eastmoney.com/pingzhongdata/%s.js" % code, retries=2,
                     headers={"Referer": "https://fund.eastmoney.com/%s.html" % code})
    except Exception:
        return {"nav": {}, "acnav": {}, "scale": []}
    nav = {}
    obj = _extract_json_var(s, "Data_netWorthTrend")
    if obj:
        for it in obj:
            try:
                d = time.strftime("%Y-%m-%d", time.gmtime(float(it["x"]) / 1000 + 8 * 3600))
                nav[d] = float(it["y"])
            except Exception:
                continue
    acnav = {}
    obj = _extract_json_var(s, "Data_ACWorthTrend")
    if obj:
        for it in obj:                 # 逐条容错：脏数据跳过而不清空整体
            try:
                d = time.strftime("%Y-%m-%d", time.gmtime(float(it[0]) / 1000 + 8 * 3600))
                acnav[d] = float(it[1])
            except Exception:
                continue
    scale = []
    obj = _extract_json_var(s, "Data_fluctuationScale")
    fs = _find_categories(obj) if obj is not None else None
    if fs:
        try:
            cats = fs.get("categories") or []
            ser = fs.get("series") or []
            if ser and isinstance(ser[0], dict) and "data" in ser[0]:
                data = ser[0]["data"]          # 旧格式: {name, data:[...]}
            else:
                data = ser                     # 新格式: series 即数值点列表
            scale = [(c, float(x.get("y"))) for c, x in zip(cats, data)
                     if isinstance(x, dict) and x.get("y") is not None]
        except Exception:
            scale = []
    meta = {"nav": nav, "acnav": acnav, "scale": scale, "fixver": 5}
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)
    time.sleep(0.5)
    return meta


# ------------------------------------------------------------------ 指标层
def nat_days(a, b):
    """两个 ISO 日期之间的自然日数。"""
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def daily_returns(closes):
    """日收益序列（防御零值，遇非正价格跳过该日）。"""
    out = []
    for i in range(1, len(closes)):
        if closes[i - 1] > 0 and closes[i] > 0:
            out.append(closes[i] / closes[i - 1] - 1)
    return out


def drawdown_series(closes):
    """水下曲线：每日收盘相对历史前高的回撤（<=0），前高只用当日及之前数据，无前视。"""
    peak, out = -1e18, []
    for v in closes:
        peak = max(peak, v)
        out.append(v / peak - 1)
    return out


def cagr(dates, closes):
    """区间年化收益；不足 0.3 年退化为总涨跌幅。"""
    yrs = nat_days(dates[0], dates[-1]) / 365.25
    return (closes[-1] / closes[0]) ** (1.0 / yrs) - 1 if yrs > 0.3 else closes[-1] / closes[0] - 1


def ulcer_index(dd_seq):
    """溃疡指数 UI：日回撤深度的均方根（百分比），衡量持续水下煎熬度。"""
    return math.sqrt(sum(d * d for d in dd_seq) / len(dd_seq)) * 100.0


def quantile(vals, q):
    """线性插值分位数（与 numpy 默认一致）；空序列返回 None。"""
    s = sorted(vals)
    if not s:
        return None
    pos = q * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def pearson(xs, ys):
    """皮尔逊相关；方差为零或样本<3 返回 None。"""
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    mx, my = st.mean(xs), st.mean(ys)
    vx, vy = st.pvariance(xs), st.pvariance(ys)
    if vx <= 0 or vy <= 0:
        return None
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / len(xs)
    return cov / math.sqrt(vx * vy)


def ols_beta(rx, ry):
    """rx 对 ry 的回归贝塔；不足20样本或 ry 零方差返回 None。"""
    if len(rx) != len(ry) or len(rx) < 20 or st.pvariance(ry) <= 0:
        return None
    mx, my = st.mean(rx), st.mean(ry)
    return sum((x - mx) * (y - my) for x, y in zip(rx, ry)) / sum((y - my) ** 2 for y in ry)


def pe_percentiles(pes):
    """每个日期的 PE 在其之前全部历史（含当日）中的分位（0~1）。
    最短历史门槛：累计 PE 样本不足 PE_MIN_HIST 时不出分位（早期分位不稳定）。"""
    out, hist = [], []
    for p in pes:
        if p is None:
            out.append(None)
        else:
            bisect.insort(hist, p)
            out.append(bisect.bisect_left(hist, p) / len(hist)
                       if len(hist) >= PE_MIN_HIST else None)
    return out


def mae_stats(closes, horizons, only_new_high):
    """MAE 最大不利偏移：买入后 h 交易日内最差浮亏分布；only_new_high=创新高日(追高)口径。"""
    # 运行最大值版：避免 O(n²) 的 max(closes[:i])
    if only_new_high:
        idxs, ranmax = [0], closes[0]
        for i in range(1, len(closes)):
            if closes[i] > ranmax:
                idxs.append(i)
                ranmax = closes[i]
    else:
        idxs = list(range(len(closes)))
    res = {}
    for h in horizons:
        vals = []
        for i in idxs:
            if i + h >= len(closes) or closes[i] <= 0:
                continue
            mn = min(closes[i + 1:i + 1 + h])
            if mn > 0:
                vals.append(mn / closes[i] - 1)
        res[h] = (dict(n=len(vals), mean=st.mean(vals), med=st.median(vals),
                       q25=quantile(vals, 0.25), worst=min(vals)) if vals else None)
    return res


# ------------------------- ZigZag 事件切分 -------------------------
def zigzag_turning_points(closes, rev):
    """ZigZag 转折点：从运行极值反向运动 ≥rev 确认转折。返回 [(idx, 'H'/'L'), ...]"""
    tps, ext_i, direction = [], 0, 0      # direction: 0未定 1上段 -1下段
    for i in range(1, len(closes)):
        v = closes[i]
        if direction >= 0:                # 上段/未定：跟踪高点
            if v > closes[ext_i]:
                ext_i = i
                if direction == 0:
                    direction = 1
            elif direction == 0 and v < closes[ext_i]:
                ext_i = i                 # 初始下跌也跟踪低点，方向仍未定
            elif direction == 1 and v <= closes[ext_i] * (1 - rev):
                tps.append((ext_i, "H"))
                direction, ext_i = -1, i
        if direction == -1:               # 下段：跟踪低点
            if v < closes[ext_i]:
                ext_i = i
            elif v >= closes[ext_i] * (1 + rev):
                tps.append((ext_i, "L"))
                direction, ext_i = 1, i
    tps.append((ext_i, "H" if direction >= 0 else "L"))
    out = []
    for tp in tps:
        if out and out[-1][1] == tp[1]:
            continue
        out.append(tp)
    return out


def zigzag_events(dates, closes, rev, extra_fn=None):
    """反转确认切分的回撤事件（H→L 一段）。
    恢复 = 从谷底反弹 ≥rev 的确认日（非收复前高）。
    该口径可把长水下期内多轮下跌拆开（见文件头说明）。"""
    tps = zigzag_turning_points(closes, rev)
    events = []
    for k in range(len(tps) - 1):
        (ip, tp_), (it, tt) = tps[k], tps[k + 1]
        if tp_ == "H" and tt == "L":
            p, t = ip, it
            rev_i = None
            for j in range(t + 1, len(closes)):
                if closes[j] >= closes[t] * (1 + rev):
                    rev_i = j
                    break
            ev = dict(peak_date=dates[p], trough_date=dates[t],
                      recovery_date=dates[rev_i] if rev_i is not None else None,
                      peak_px=closes[p], trough_px=closes[t],
                      depth=closes[t] / closes[p] - 1,
                      down_t=t - p, up_t=(rev_i - t) if rev_i is not None else None)
            if extra_fn:
                ev.update(extra_fn(p, t, rev_i))
            events.append(ev)
    return events


# ------------------------------------------------------------------ 分析层
def load_index(asset, index_start, etf_start, use_cache=True):
    """按 idx_src 取指数序列：cs=中证官网(含PE)，tx=腾讯备源；cs 失败且为 000/399 码时自动降级腾讯。"""
    src = asset["idx_src"]
    if src == "self":
        return None
    if src == "cs":
        ds, cs, ps, meta = fetch_index_cs(asset["idx"][1], index_start)
        if ds:
            return dict(dates=ds, closes=cs, pes=ps,
                        name=meta.get("name") or asset["idx"][2], src="中证官网(含PE)")
        # cs 不可达且是 000/399 交易所代码 → 腾讯备源
        code = asset["idx"][1]
        if code[:3] in ("000", "399"):
            mkt = "sh" if code[:3] == "000" else "sz"
            ds, cs = fetch_index_tx(mkt, code, index_start)
            if ds:
                return dict(dates=ds, closes=cs, pes=[None] * len(ds),
                            name=asset["idx"][2], src="腾讯备源(无PE)")
        return None   # H/93 系代码若官网不可达 → 交给上层用 ETF 自身代指并打标
    if src == "tx":
        mkt, code, nm = asset["idx"]
        ds, cs = fetch_index_tx(mkt, code, index_start)
        if ds:
            return dict(dates=ds, closes=cs, pes=[None] * len(ds), name=nm, src="腾讯备源(无PE)")
    return None


def analyze_index(idx):
    """指数层六维分析：水下序列、ZigZag 事件、UI/Calmar、档位计数、MAE、PE 分位。"""
    d, c = idx["dates"], idx["closes"]
    dd = drawdown_series(c)
    pes = idx.get("pes") or []
    pe_pct = pe_percentiles(pes)

    def _extra(p, t, r):
        return dict(peak_pe=pes[p] if p < len(pes) else None,
                    peak_pe_pct=pe_pct[p] if p < len(pe_pct) else None)

    events = zigzag_events(d, c, ASSET_REV, _extra)
    mdd = min(dd)
    mdd_i = dd.index(mdd)
    peak_i = c[:mdd_i + 1].index(max(c[:mdd_i + 1]))
    last_flat = max(i for i, v in enumerate(dd) if v == 0)
    cg = cagr(d, c)
    ui = ulcer_index(dd)
    return dict(dates=d, closes=c, dd=dd, events=events, mdd=mdd,
                mdd_peak=d[peak_i], mdd_trough=d[mdd_i],
                cur_dd=dd[-1], cur_peak=d[last_flat],
                years=nat_days(d[0], d[-1]) / 365.25, cagr=cg, ui=ui,
                calmar=cg / abs(mdd) if mdd < 0 else None,
                martin=cg * 100 / ui if ui > 0 else None,
                bin_counts={t: sum(1 for e in events if e["depth"] <= -t / 100) for t in DD_BINS},
                bin_share={t: sum(1 for x in dd if x <= -t / 100) / len(dd) for t in DD_BINS},
                mae_high=mae_stats(c, [20, 60, 120, 250], True),
                mae_any=mae_stats(c, [20, 60, 120, 250], False),
                pes=pes, pe_pct=pe_pct,
                cur_pe=pes[-1] if pes and pes[-1] is not None else None,
                cur_pe_pct=pe_pct[-1] if pe_pct else None,
                pe_since=next((d[i] for i, p in enumerate(pes) if p is not None), None))


def market_events(bench_idx):
    """市场级事件：沪深300 反转确认(15%)切分且深度≥15% 的下跌段。
    窗口 = 峰值日 ~ 反转确认日（下跌+筑底阶段，聚类主体）。"""
    evs = [e for e in zigzag_events(bench_idx["dates"], bench_idx["closes"], BENCH_REV)
           if e["depth"] <= -THRESH]
    last = bench_idx["dates"][-1]
    return [dict(e, end=e["recovery_date"] or last) for e in evs]


def event_id_for_date(dstr, mevts):
    """日期属于哪个市场级事件窗口（含谷底前后15自然日缓冲）；无则 -1。"""
    for k, e in enumerate(mevts):
        if e["peak_date"] <= dstr <= e["end"]:
            return k
    try:
        dd0 = date.fromisoformat(dstr)
        for k, e in enumerate(mevts):
            t0 = date.fromisoformat(e["trough_date"])
            if abs((dd0 - t0).days) <= 15:
                return k
    except Exception:
        pass
    return -1


def classify_events(events, mevts):
    """资产事件打标签：与任一市场级事件窗口重叠=市场级，否则=品种特有。"""
    tagged = []
    for e in events:
        e2 = dict(e)
        hit = next((k for k, ev in enumerate(mevts)
                    if (ev["peak_date"] <= e["trough_date"] <= ev["end"]) or
                       (ev["peak_date"] <= e["peak_date"] <= ev["end"])), None)
        e2["market"] = "市场级" if hit is not None else "品种特有"
        e2["ev_id"] = hit
        tagged.append(e2)
    return tagged


# ---------------- v3 二维条件表 ----------------
def xy_tier(a_dd, b_dd):
    """二维档位映射：基准水下深度->M0/M1/M2，资产水下深度->Y0~Y3（边界见常量区）。"""
    xi = "M2" if b_dd <= -X_TH_M2 else ("M1" if b_dd <= -X_TH_M1 else "M0")
    if a_dd <= -Y_TH[2]:
        yi = "Y3"
    elif a_dd <= -Y_TH[1]:
        yi = "Y2"
    elif a_dd <= -Y_TH[0]:
        yi = "Y1"
    else:
        yi = "Y0"
    return xi, yi


def cycle_peaks(mevts):
    """周期划分锚点：各市场级事件的峰值日。周期 k = [peak_k, peak_{k+1})，
    即"下跌+筑底+随后的反弹"统一归入同一轮，杜绝反弹期被拆成年轮。"""
    return [e["peak_date"] for e in mevts]


def cycle_label(d, peaks):
    """日期 d 所属周期：最后一个 peak_k ≤ d → C{k+1}；早于首峰 → C0（样本罕少）。"""
    lo = None
    for k, pk in enumerate(peaks):
        if pk <= d:
            lo = k
        else:
            break
    return "C0" if lo is None else ("C%d" % (lo + 1))


def bench_lookup(bdates, bmap, d, max_lag=BENCH_LAG_MAX):
    """基准查值：精确日期优先；缺失时回退最近的前一个基准日（≤max_lag 自然日），
    避免资产有数据而基准休市导致超额整条丢失。找不到返回 None。"""
    v = bmap.get(d)
    if v is not None:
        return v, 0
    i = bisect.bisect_left(bdates, d) - 1
    if i >= 0:
        lag = (date.fromisoformat(d) - date.fromisoformat(bdates[i])).days
        if 0 < lag <= max_lag:
            return bmap[bdates[i]], lag
    return None, None


def build_2d_samples(ia, bench, mevts, bench_use=True):
    """逐日二维样本：X=基准当日水下档，Y=资产当日水下档。
    关键口径（v3.1 修正）：
      * 次日入场：信号日收盘确认，ENTRY_LAG 日后收盘入场，前瞻 h = 入场日收盘 → h 交易日后收盘；
      * 日期对齐：基准收益按 资产入场日/到期日 的日期去基准序列里查，不做下标偏移，
        免受两边交易日历不一致（备源缺日/海外休市）的影响；
      * 防泄漏：训练样本要求 到期日 也 ≤ TRAIN_END（250日窗口不再伸进检验期）；
      * 预热：资产序列前 WARMUP_DAYS 个交易日不进样本（起点期 dd 偏浅，易误分 Y0）；
      * bench_use=False（跨境/商品）：不用沪深300 的状态与超额，轮按自然年记。
    前瞻收益按各窗口自行截断（窗口未走完 → 该窗口 None）。"""
    dates, closes, dds = ia["dates"], ia["closes"], ia["dd"]
    n = len(closes)
    bdates = sorted(bench["dates"])
    bmap = dict(zip(bench["dates"], bench["closes"]))
    bddm = dict(zip(bench["dates"], bench["dd"]))
    peaks = cycle_peaks(mevts)
    out = []
    for i in range(WARMUP_DAYS, n):
        d = dates[i]
        j = i + ENTRY_LAG                        # 入场日下标
        if j >= n:
            continue
        if bench_use:
            bd = bddm.get(d)
            if bd is None:
                continue
            xi, yi = xy_tier(dds[i], bd)
            cyc = cycle_label(d, peaks)          # v3.2: 轮=市场周期（反弹期归同轮）
        else:
            xi, yi = "", xy_tier(dds[i], 0)[1]
            cyc = "Y" + d[:4]                    # 跨境/商品无 A 股周期，按自然年
        row = dict(date=d, i=i, xi=xi, yi=yi, depth=round(dds[i] * 100, 1),
                   cyc=cyc, seg=0, h={}, tr_h={})
        d_entry, d_end_base = dates[j], j
        for h in FWD_HORIZONS:
            k = d_end_base + h                   # 到期日下标
            if k < n:
                d_end = dates[k]
                af = closes[k] / closes[j] - 1
                ex = None
                if bench_use:
                    be, _ = bench_lookup(bdates, bmap, d_entry)
                    bx, _ = bench_lookup(bdates, bmap, d_end)
                    if be is not None and bx is not None and be > 0:
                        ex = af - (bx / be - 1)
                row["h"][h] = (af, ex)
                row["tr_h"][h] = d_end <= TRAIN_END   # 防泄漏：到期日落在训练期才算训练样本
            else:
                row["h"][h] = None
                row["tr_h"][h] = False
        out.append(row)
    # 段号（资产内逐格计数，仅供明细导出；统计层的段数按类别合并日期重算）
    last, segno = {}, {}
    for row in out:
        key = (row["xi"], row["yi"])
        if key not in segno:
            segno[key] = 0
        elif row["i"] - last[key] > SEG_GAP:
            segno[key] += 1
        row["seg"] = segno[key]
        last[key] = row["i"]
    return out


def _merged_segs(dates_seq, cal=None):
    """类别层段数：格内日期排序去重后，相邻两个日期在交易日历上的间隔
    > SEG_GAP 记新段。cal 为 日期→序号 的交易日历映射（类别资产全序列构造）。
    多资产同轮熊市各算一段 → 样本虚高的问题在此消除。
    无日历时退化为自然日近似（20 交易日约 32 自然日）。"""
    ds = sorted(set(dates_seq))
    if not ds:
        return 0
    if cal is not None:
        gaps = [cal.get(d, 10**6) - cal.get(p, 0) for p, d in zip(ds, ds[1:])]
        th = SEG_GAP
    else:
        gaps = [(date.fromisoformat(d) - date.fromisoformat(p)).days
                for p, d in zip(ds, ds[1:])]
        th = int(SEG_GAP * 1.6)
    segs = 1
    for g in gaps:
        if g > th:
            segs += 1
    return segs


def _daily_collapse(rows, h):
    """按日期聚合（v3.3 核心修正）：类别内多资产同日同格 → 该日取各资产收益的中位。
    唯一观测单位=日期，与『跨资产汇总不增加有效样本』原则一致。
    返回 [(date, ret, ex, is_train)]，ex 可为 None（该日全部资产超额缺失或部分缺失
    时取有效值的中位）。"""
    by_day = {}
    for r in rows:
        if r["h"][h] is None:
            continue
        by_day.setdefault(r["date"], []).append(r)
    out = []
    for d in sorted(by_day):
        rs = by_day[d]
        rets = [r["h"][h][0] for r in rs]
        exs = [r["h"][h][1] for r in rs if r["h"][h][1] is not None]
        cyc = rs[0]["cyc"]
        tr = rs[0]["tr_h"][h]
        out.append((d, st.median(rets),
                    st.median(exs) if exs else None, tr, cyc))
    return out


def cell_stats(rows, cal=None):
    """单格统计（v3.3）。**观测单位 = 日期**（同日多资产先取中位，见 _daily_collapse），
    此前版本把同日多资产行当独立观测，med/win/q25/n/轮内天数均被虚增。
      n_seg = 合并日期后的段数；轮 = 市场周期 Cn（跨境/商品为年轮 Yn）；
      n_ev = 日级天数 ≥ EV_MIN_DAYS 的轮数。
      年轮模式（全部轮为 Yn，仅跨境/商品一维表出现）：可信判定只看 n_seg。
      同号口径：同号比例 = 与多数方向一致的轮数 / 合格轮数。"""
    res = {}
    for h in FWD_HORIZONS:
        daily = _daily_collapse(rows, h)
        valid = [x for x in daily if x[1] is not None]
        by = {}
        for x in valid:
            by.setdefault(x[4], []).append(x[1])
        qual = {k: v for k, v in by.items() if len(v) >= EV_MIN_DAYS}
        year_mode = qual and all(k.startswith("Y") for k in qual)
        cycmeds = [st.median(v) for v in qual.values()]
        vals = [x[1] for x in valid]
        exs = [x[2] for x in valid if x[2] is not None]
        trn = [x[1] for x in valid if x[3]]
        tst = [x[1] for x in valid if not x[3]]
        # 同号比例（以多数轮的方向为基准方向）
        same_ratio = None
        maj_pos = None
        if cycmeds:
            npos = sum(1 for v in cycmeds if v > 0)
            nneg = sum(1 for v in cycmeds if v < 0)
            if npos + nneg > 0:
                maj_pos = npos >= nneg
                same = npos if maj_pos else nneg
                same_ratio = same / (npos + nneg)   # 分母剔除中位恰为0的轮
        res[h] = dict(
            n=len(vals),
            n_seg=_merged_segs([x[0] for x in valid], cal),
            n_ev=len(qual), year_mode=bool(year_mode),
            ev_need=None if year_mode else MIN_EV,   # 年轮模式不设轮数门槛
            med=st.median(vals) if vals else None,
            q25=quantile(vals, 0.25) if vals else None,
            win=(sum(1 for v in vals if v > 0) / len(vals)) if vals else None,
            exm=st.median(exs) if exs else None, ex_n=len(exs),
            cyc_min=min(cycmeds) if cycmeds else None,
            cyc_max=max(cycmeds) if cycmeds else None,
            same_ratio=same_ratio, maj_pos=maj_pos,
            trn=st.median(trn) if trn else None, trn_n=len(trn),
            tst=st.median(tst) if tst else None, tst_n=len(tst))
    return res


def window_trust(x):
    """该窗口是否可信：轮=周期时看 n_seg + n_ev；
    年轮模式（跨境/商品一维）只用 n_seg（年份数不是独立行情轮）。"""
    if x["ev_need"] is None:
        return x["n_seg"] >= MIN_SEG
    return x["n_seg"] >= MIN_SEG and x["n_ev"] >= x["ev_need"]


def primary_window(cst):
    """格子的主窗口：250 → 120 → 60（取有数据的第一个）"""
    for h in (250, 120, 60):
        if cst[h]["n"]:
            return h
    return 250


def build_cell_entries(cells, cal=None):
    """按预注册规则输出格子（v3.1）：
    1) 可信判定按主窗口；M0×Y3 同样判定（不达标标灰，标签仍为特有）；
    2) 合并：两侧均不可信才合并，先 Y2+Y3（同M），再 M1+M2（同Y）；
       参与过合并的格永不再进入后续合并（absorbed 拦截，防重复计数）；
    3) M0 永不并入；可信单列格永不被吸收；合并后仍不可信 → 灰显。"""
    def cell_status(rows, is_specific=False):
        if not rows:
            return None
        cst = cell_stats(rows, cal)
        h = primary_window(cst)
        ok = window_trust(cst[h])
        if is_specific:
            return "特有" if ok else "特有·灰"
        return "ok" if ok else "灰"

    status, used = {}, set()
    for xi in ("M0", "M1", "M2"):
        for yi in ("Y0", "Y1", "Y2", "Y3"):
            status[(xi, yi)] = cell_status(cells.get((xi, yi)),
                                           is_specific=(xi == "M0" and yi == "Y3"))

    def mergeable(*keys):
        return all(status[k] in (None, "灰", "特有·灰") for k in keys) and \
               any(cells.get(k) and status[k] is not None for k in keys)

    merged = []
    # 第一优先：Y2+（同 M，两侧均不可信）
    for xi in ("M1", "M2"):
        a, b = (xi, "Y2"), (xi, "Y3")
        if mergeable(a, b):
            m = cells.get(a, []) + cells.get(b, [])
            cst = cell_stats(m, cal)
            if window_trust(cst[primary_window(cst)]):
                merged.append(dict(lx=xi, ly="Y2+", rows=m, status="ok", cal=cal))
                used.update({a, b})
                status[a] = status[b] = None
    # 第二优先：M1+（同 Y 档；absorbed 的格不再参与）
    for yi in ("Y0", "Y1", "Y2", "Y3"):
        a, b = ("M1", yi), ("M2", yi)
        if a in used or b in used:
            continue
        if mergeable(a, b):
            m = cells.get(a, []) + cells.get(b, [])
            cst = cell_stats(m, cal)
            if window_trust(cst[primary_window(cst)]):
                merged.append(dict(lx="M1+", ly=yi, rows=m, status="ok", cal=cal))
                used.update({a, b})
                status[a] = status[b] = None
    out = []
    # 输出未合并的单格：被合并格(status 已置 None 且在 used 中)在此被跳过，
    # 其样本只出现在 Y2+/M1+ 合并行，不会双重计入。
    for xi in ("M0", "M1", "M2"):
        for yi in ("Y0", "Y1", "Y2", "Y3"):
            s = status[(xi, yi)]
            if not s or ((xi, yi) in used and s is None):
                if (xi, yi) in used:
                    continue
                if not cells.get((xi, yi)):
                    continue
            if (xi, yi) in used:
                continue
            label = yi
            if s in ("特有", "特有·灰"):
                label = "Y3·品种特有"
            out.append(dict(lx=xi, ly=label, rows=cells[(xi, yi)], status=s, cal=cal))
    out.extend(merged)
    return out


def compute_2d(analyses, bench, mevts):
    """分类汇总：同指数去重；跨境/商品 bench_use=False（不用300事件与超额）"""
    res = dict(cats=OrderedDict(), bench=None, oned=[])
    for cat in ("宽基", "红利低波", "行业主题"):
        pool = [a for a in analyses
                if a["cat"] == cat and a.get("idx_code") != BENCH_INDEX["code"]]
        reps = OrderedDict()
        for a in pool:
            reps.setdefault(a["idx_code"], a)
        cells = {}
        cal_dates = sorted(set(d for a in reps.values() for d in a["dates"]))
        cal = {d: p for p, d in enumerate(cal_dates)}
        for a in reps.values():
            for r in a["samples2d"]:
                r2 = dict(r)
                r2["_asset"] = a["code"]
                cells.setdefault((r["xi"], r["yi"]), []).append(r2)
        res["cats"][cat] = dict(reps=list(reps.values()), cal=cal,
                                entries=build_cell_entries(cells, cal))
    bench_a = [a for a in analyses if a.get("idx_code") == BENCH_INDEX["code"]]
    if bench_a:
        res["bench"] = build_y1d(bench_a[0])
    for a in analyses:
        if a["cat"] in ("跨境QDII", "商品"):
            res["oned"].append((a, build_y1d(a)))
    return res


def build_y1d(ia):
    """一维（仅 Y 档）：与二维同一套可信判定；跨境/商品为年轮模式（仅以段数判定可信）"""
    cells = {}
    for r in ia["samples2d"]:
        r2 = dict(r)
        r2["_asset"] = ia["code"]
        cells.setdefault(r["yi"], []).append(r2)
    cal = {d: p for p, d in enumerate(ia["dates"])}
    entries = []
    for yi in ("Y0", "Y1", "Y2", "Y3"):
        if yi not in cells:
            continue
        cst = cell_stats(cells[yi], cal)
        h = primary_window(cst)
        entries.append(dict(lx="", ly=yi, rows=cells[yi],
                            status="ok" if window_trust(cst[h]) else "灰", cal=cal))
    return dict(entries=entries)


def _cell_line(cs_, h):
    """渲染单元格"中位/胜率/超额(n=天数)"；窗口不可信加 ⚠，超额样本缺口标注 n。"""
    x = cs_[h]
    if not x["n"]:
        return "—"
    exs = fmt_pct(x["exm"], d=1) if x["exm"] is not None else "—"
    if x["ex_n"] and x["ex_n"] < x["n"]:
        exs += "(n=%d)" % x["ex_n"]          # 超额有效样本数小于收益样本数时显式标注
    s = "%s / %s%% / %s (n=%d)" % (fmt_pct(x["med"], d=1), "%.0f" % (x["win"] * 100),
                                   exs, x["n"])
    if not window_trust(x):
        s = "⚠" + s
    return s


def _dirmark(cs_):
    """训→检方向：主窗口两期中位同号=✓同向，否则 ✗反向，缺样本为 —。"""
    h = primary_window(cs_)
    tr, te = cs_[h]["trn"], cs_[h]["tst"]
    if tr is None or te is None:
        return "—"
    if tr > 0 and te > 0:
        return "✓同向(+)"
    if tr < 0 and te < 0:
        return "✓同向(−)"
    return "✗反向"


def render_dist_section(cell_data):
    """4A 样本分布：只看样本数，不看任何收益数字（预注册精神：样本与结果分离）"""
    L = ["", "## 四、格子样本分布（先看样本，后看结果）", "",
         "段数=类别内合并日期后计数（多资产同轮熊市不重复计段）；轮数=样本天数≥{evmin} 的"
         "市场周期轮（周期 k = 事件 k 峰值 → 下一事件峰值，反弹期归入同轮；"
         "跨境/商品一维表为年轮(年轮模式仅以段数判定可信)）。"
         "⚠=该窗口不可信（门槛 n_seg≥{seg} 且周期轮≥{ev}）。".format(
             evmin=EV_MIN_DAYS, seg=MIN_SEG, ev=MIN_EV), ""]
    for cat, info in cell_data["cats"].items():
        L.append("### %s" % cat)
        L.append("")
        L.append("| 状态×档 | 60日: 天数 | 段/轮 | 120日: 天数 | 段/轮 | 250日: 天数 | 段/轮 |")
        L.append("|---|---|---|---|---|---|---|")
        for e in sorted(info["entries"], key=lambda x: (x["lx"], x["ly"])):
            cst = cell_stats(e["rows"], e.get("cal"))
            cells = []
            for h in (60, 120, 250):
                x = cst[h]
                cells.append("%d%s" % (x["n"], "" if window_trust(x) else "⚠"))
                cells.append("%d / %d%s" % (x["n_seg"], x["n_ev"],
                                             "(年轮)" if x["year_mode"] else ""))
            L.append("| %s × %s | %s | %s | %s | %s | %s | %s |" % (
                e["lx"], e["ly"], *cells))
        L.append("")
    return "\n".join(L)


def render_2d_section(cell_data, mevts, sens):
    """第五章：二维条件前瞻表（1D 表、分资产训检方向、采纳候选与拦截公示、ZigZag 敏感性）。"""
    L = ["", "## 五、二维条件前瞻表（市场状态 × 资产回撤档）", "",
         "**预注册参数见报告头指纹。每格读法**：`中位 / 胜率 / 超额中位 (n=天数)`，"
         "前缀 ⚠=该窗口样本不达可信门槛。超额=相对沪深300 同期"
         "（**红利低波类含约 -2~3%/年 股息口径偏差**：价格指数对价格指数，红利方的股息未计入，"
         "250 日超额被机械低估，读超额列请打折）。`训→检`为 250 日（无则 120）两期中位是否同号"
         "（训练样本已按『到期日≤2016-12-31』防泄漏截断，故训练/检验样本数与总天数不等）。"
         "M0×Y3 为结构性『品种特有下跌』，同样做可信判定。", "",
         "> 12 格 × 3 窗口 × 多类别必然出现若干碰巧好看的格子（多重比较）。"
         "采纳标准（五道闸门）：该窗口可信 + 同号比例≥%.0f%% + 训检同号 + 训检样本各 ≥%d 日 +"
         " 超额与中位同号，全部通过且逻辑说得通才构成候选。" % (EX_SAME_MIN * 100, CAND_MIN_N), ""]
    for cat, info in cell_data["cats"].items():
        reps = "、".join("%s(%s)" % (a["name"], a["idx_code"]) for a in info["reps"])
        L.append("")
        L.append("### %s%s" % (cat, "（指数自我净化，偏乐观，仅参考）" if cat == "行业主题" else ""))
        L.append("")
        L.append("同指数去重后样本：%s" % reps)
        L.append("")
        L.append("| 状态×档 | 60日 | 120日 | 250日 | 段数* | 轮数* | 250日各轮区间 | 训→检 | 状态 |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for e in sorted(info["entries"], key=lambda x: (x["lx"], x["ly"])):
            cst = cell_stats(e["rows"], e.get("cal"))
            h = primary_window(cst)
            xh = cst[h]
            if xh["cyc_min"] is None:
                cm = "—"
            else:
                if xh["same_ratio"] is None:
                    sgn = ""
                else:
                    d_ = "+" if xh["maj_pos"] else "−"
                    sgn = " 同号%.0f%%(%s)" % (xh["same_ratio"] * 100, d_)
                cm = "[%s, %s]%s" % (fmt_pct(xh["cyc_min"], d=0),
                                     fmt_pct(xh["cyc_max"], d=0), sgn)
            L.append("| %s × %s | %s | %s | %s | %d | %d%s | %s | %s | %s |" % (
                e["lx"], e["ly"], _cell_line(cst, 60), _cell_line(cst, 120),
                _cell_line(cst, 250), xh["n_seg"], xh["n_ev"],
                "(年轮)" if xh["year_mode"] else "", cm, _dirmark(cst), e["status"]))
        L.append("")
        L.append("> *段数/轮数为主窗口（250→120→60）口径；灰=主窗口不可信，只陈列不解读；"
                 "『特有·灰』=品种特有但样本不足。")
    # 分资产训检方向（类别内混合资产长度差异的显式披露）
    L.append("")
    L.append("### 类别内分资产 训→检 方向（防止把成分变化误读为规律变化）")
    L.append("")
    L.append("宽基类四指数历史长度不同（科创50/创业板无训练期样本），下表逐资产看方向：")
    L.append("")
    L.append("| 类别 | 格 | 资产 | 训练中位(n) | 检验中位(n) | 方向 |")
    L.append("|---|---|---|---|---|---|")
    for cat, info in cell_data["cats"].items():
        for e in sorted(info["entries"], key=lambda x: (x["lx"], x["ly"])):
            if not e["status"].startswith("ok") and e["status"] != "特有":
                continue
            by_asset = {}
            for r in e["rows"]:
                by_asset.setdefault(r["_asset"], []).append(r)
            for a in info["reps"]:
                rs = by_asset.get(a["code"])
                if not rs:
                    continue
                cst = cell_stats(rs, e.get("cal"))
                h = primary_window(cst)
                tr, te = cst[h]["trn"], cst[h]["tst"]
                if tr is None and te is None:
                    continue
                mk = "—" if (tr is None or te is None) else \
                     ("✓同向" if (tr > 0) == (te > 0) else "✗反向")
                L.append("| %s | %s×%s | %s | %s | %s | %s |" % (
                    cat, e["lx"], e["ly"], a["name"],
                    "%s(%d)" % (fmt_pct(tr, d=0), cst[h]["trn_n"]) if tr is not None else "—",
                    "%s(%d)" % (fmt_pct(te, d=0), cst[h]["tst_n"]) if te is not None else "—",
                    mk))
    # 1D 表
    if cell_data["bench"]:
        L.append("")
        L.append("### 基准（沪深300ETF）：X 与 Y 共线，二维退化，只做一维")
        L.append("")
        L.append("| 回撤档 | 60日 | 120日 | 250日 | 段数 | 轮数 |")
        L.append("|---|---|---|---|---|---|")
        for e in cell_data["bench"]["entries"]:
            cst = cell_stats(e["rows"], e.get("cal"))
            h = primary_window(cst)
            L.append("| %s | %s | %s | %s | %d | %d |" % (
                e["ly"], _cell_line(cst, 60), _cell_line(cst, 120), _cell_line(cst, 250),
                cst[h]["n_seg"], cst[h]["n_ev"]))
    for a, y1 in cell_data["oned"]:
        L.append("")
        L.append("### %s（%s，仅一维；轮按自然年，不对沪深300算超额）" % (
            a["name"], "ETF累计净值代指" if "净值" in a["idx_disp"] else a["idx_disp"]))
        L.append("")
        L.append("| 回撤档 | 60日 | 120日 | 250日 | 段数 | 轮数(年) |")
        L.append("|---|---|---|---|---|---|")
        for e in y1["entries"]:
            cst = cell_stats(e["rows"], e.get("cal"))
            h = primary_window(cst)
            L.append("| %s | %s | %s | %s | %d | %d |" % (
                e["ly"], _cell_line(cst, 60), _cell_line(cst, 120), _cell_line(cst, 250),
                cst[h]["n_seg"], cst[h]["n_ev"]))
    # 采纳候选
    L.append("")
    L.append("### 采纳候选（自动筛选，闸门参数见预注册指纹）")
    L.append("")
    L.append("五道闸门全部通过才入选：①该窗口可信（n_seg≥%d、周期轮≥%d）；②同号比例≥%.0f%%"
             "（分母剔除中位恰为 0 的轮）；③训练/检验两期中位同号；**④训、检两期日级样本均 ≥%d**"
             "（防小样本误导）；**⑤超额中位与收益中位同号**（防仅靠大盘上涨的格）。"
             "逻辑合理性仍需人工判断。" % (MIN_SEG, MIN_EV, EX_SAME_MIN * 100, CAND_MIN_N))
    L.append("")
    cand = []
    reject = []
    for cat, info in cell_data["cats"].items():
        for e in info["entries"]:
            if e["status"] != "ok":
                continue
            cst = cell_stats(e["rows"], e.get("cal"))
            h = primary_window(cst)
            x = cst[h]
            same_ok = x["same_ratio"] is not None and x["same_ratio"] >= EX_SAME_MIN
            dir_ok = (x["trn"] is not None and x["tst"] is not None and
                      (x["trn"] > 0) == (x["tst"] > 0))
            nn_ok = (x["trn_n"] >= CAND_MIN_N and x["tst_n"] >= CAND_MIN_N)
            ex_ok = (not CAND_EX_ALIGNED or x["exm"] is None or
                     (x["exm"] > 0) == ((x["med"] or 0) > 0))
            if same_ok and dir_ok and nn_ok and ex_ok:
                cand.append((cat, e["lx"], e["ly"], h, x))
            elif same_ok and dir_ok:
                why = []
                if not nn_ok:
                    why.append("训/检样本 %d/%d<%d" % (x["trn_n"], x["tst_n"], CAND_MIN_N))
                if not ex_ok:
                    why.append("超额(%s)与中位(%s)异号" % (fmt_pct(x["exm"], d=1),
                                                          fmt_pct(x["med"], d=1)))
                reject.append((cat, e["lx"], e["ly"], h, x, "；".join(why)))
    if cand:
        L.append("| 类别 | 格 | 窗口 | 中位 | 胜率 | 超额 | 训→检(n) | 同号比例 |")
        L.append("|---|---|---|---|---|---|---|---|")
        for cat, lx, ly, h, x in cand:
            L.append("| %s | %s×%s | %d日 | %s | %s | %s | %s(%d) → %s(%d) | %.0f%%%s |" % (
                cat, lx, ly, h, fmt_pct(x["med"]), "%.0f%%" % (x["win"] * 100),
                fmt_pct(x["exm"]), fmt_pct(x["trn"], d=0), x["trn_n"],
                fmt_pct(x["tst"], d=0), x["tst_n"],
                x["same_ratio"] * 100, "+" if x["maj_pos"] else "−"))
    else:
        L.append("（无格子通过全部五道闸门——这本身即结论：仅凭回撤深度的择时信息量不足。）")
    if reject:
        L.append("")
        L.append("**前两闸通过但被后三闸拦截**（样本数 / 超额方向）：")
        L.append("")
        L.append("| 类别 | 格 | 窗口 | 训→检(n) | 拦截原因 |")
        L.append("|---|---|---|---|---|")
        for cat, lx, ly, h, x, why in reject:
            L.append("| %s | %s×%s | %d日 | %s(%d) → %s(%d) | %s |" % (
                cat, lx, ly, h, fmt_pct(x["trn"], d=0), x["trn_n"],
                fmt_pct(x["tst"], d=0), x["tst_n"], why))
    # ZigZag 敏感性
    L.append("")
    L.append("### ZigZag 阈值敏感性（只看事件数，不看收益）")
    L.append("")
    L.append("| 阈值 | 沪深300市场级事件数(深度≥15%) |")
    L.append("|---|---|")
    for r_, cnt in sens:
        L.append("| 反转确认 %.0f%% | %d |" % (r_ * 100, cnt))
    L.append("")
    L.append("> 边界预注册后未调整；敏感性仅供评估切分稳健性，不用于回择参数。")
    L.append("")
    return "\n".join(L)

def try_full_return(asset, index_start):
    """宽基/000系指数自动尝试全收益版本（中证命名规则：000xxx → H00xxx）。
    成功返回 dict(dates,closes,is_full_return=True)，失败返回 None。"""
    if not asset["idx"] or not asset["idx_src"] == "cs":
        return None
    code = asset["idx"][1]
    if code[:3] != "000":
        return None
    tr_code = "H00" + code[3:]
    if tr_code == code:
        return None
    try:
        ds, cs, _, meta = fetch_index_cs(tr_code, index_start)
    except Exception:
        return None
    if len(ds) > 200 and "全收益" in (meta.get("name") or tr_code):
        return dict(dates=ds, closes=cs,
                    name=(meta.get("name") or tr_code),
                    is_full_return=True)
    return None


def validate_etf(bars, idx, fund_meta):
    """ETF 执行验证：流动性/规模/折溢价(60日)/跟踪误差(剔异常)/年化偏离（全收益基准时用累计净值）。"""
    ed = [b.date for b in bars]
    ec = [b.close for b in bars]
    v = dict(liquidity_med=None, liquidity_p20=None, premium_now=None, premium_60d=None,
             premium_60d_max=None, scale_now=None, te=None, beta=None, corr=None,
             ann_dev=None, overlap_years=None)
    if len(ec) > 60:
        v["liquidity_med"] = st.median([b.amount for b in bars[-250:]]) / 1e8
        v["liquidity_p20"] = quantile([b.amount for b in bars[-250:]], 0.2) / 1e8
    scale = fund_meta.get("scale") or []
    if scale:
        v["scale_now"] = scale[-1][1]
    nav = fund_meta.get("nav") or {}
    closes_map = dict(zip(ed, ec))
    common = [dt for dt in sorted(closes_map) if dt in nav][-60:]
    if common:
        prem = [closes_map[dt] / nav[dt] - 1 for dt in common]
        v["premium_now"] = prem[-1]
        v["premium_60d"] = st.median(prem)
        v["premium_60d_max"] = max(abs(x) for x in prem)
    # 口径统一：优先"ETF累计净值 vs 指数全收益"（两者都含分红，
    # 剩余差异即费用与跟踪能力）；无全收益指数时退回"场内价格 vs 价格指数"并标注口径
    basis = "价格指数口径"
    if idx:
        es_map = closes_map
        imap = dict(zip(idx["dates"], idx["closes"]))
        if idx.get("is_full_return"):
            ac = {k: v for k, v in (fund_meta.get("acnav") or {}).items() if v and v > 0.01}
            if len(ac) > 200:
                es_map = ac
                basis = "全收益口径(净值vs全收益)"
        cdates = [dt for dt in sorted(es_map) if dt in imap]
        if len(cdates) > 120:
            ec2 = [es_map[dt] for dt in cdates]
            ic2 = [imap[dt] for dt in cdates]
            er, ir = daily_returns(ec2), daily_returns(ic2)
            if len(er) == len(ir) and er:
                # 剔除单日 |diff|>20% 的样本（拆分/复权错位/停牌异动），避免污染TE
                pairs = [(x, y) for x, y in zip(er, ir) if abs(x - y) < 0.20]
                diff = [x - y for x, y in pairs]
                if len(diff) > 0.8 * len(er):
                    v["te"] = st.pstdev(diff) * math.sqrt(244) * 100
                    v["corr"] = pearson([p[0] for p in pairs], [p[1] for p in pairs])
                    v["beta"] = ols_beta([p[0] for p in pairs], [p[1] for p in pairs])
                yrs = nat_days(cdates[0], cdates[-1]) / 365.25
                v["overlap_years"] = yrs
                if yrs > 0.3:
                    v["ann_dev"] = ((ec2[-1] / ec2[0]) ** (1 / yrs) -
                                    (ic2[-1] / ic2[0]) ** (1 / yrs)) * 100
    v["basis"] = basis
    return v


def bench_compare(idx_dates, idx_closes, bench):
    """资产指数 vs 沪深300 同期：相关、Beta、回撤比 -> "系统性/高β/独立行情"定性。"""
    bmap = dict(zip(bench["dates"], bench["closes"]))
    common = [dt for dt in idx_dates if dt in bmap]
    if len(common) < 60:
        return None
    i_of = {dt: i for i, dt in enumerate(idx_dates)}
    ec = [idx_closes[i_of[dt]] for dt in common]
    bc = [bmap[dt] for dt in common]
    er, br = daily_returns(ec), daily_returns(bc)
    corr = pearson(er, br)
    mdd_e, mdd_b = min(drawdown_series(ec)), min(drawdown_series(bc))
    beta = ols_beta(er, br)
    verdict = "样本不足"
    if corr is not None and mdd_b < 0:
        ratio = mdd_e / mdd_b
        if corr >= 0.85 and ratio < 1.25:
            verdict = "系统性为主(≈大盘)"
        elif corr >= 0.6:
            verdict = "跟跌大盘但更深(高β)" if ratio >= 1.25 else "与大盘高度联动"
        elif corr >= 0.4:
            verdict = "半独立(系统性+自身周期)"
        else:
            verdict = "独立行情(自身周期)"
    return dict(common=common, corr=corr, beta=beta, mdd_e=mdd_e, mdd_b=mdd_b, verdict=verdict)


# ------------------------------------------------------------------ 渲染层
def fmt_pct(x, sign=True, d=1):
    """百分比格式化；None 输出 "-"。"""
    if x is None:
        return "-"
    return ("%+." + str(d) + "f%%") % (x * 100,) if sign else ("%." + str(d) + "f%%") % (x * 100,)


def render_intro(pool_rows, bench_name):
    """第一章：标的池与分类表。"""
    L = ["# ETF 回撤研究报告 v3.5（指数事件库 + 预注册二维条件表 + 执行验证·规则冻结版）", "",
         "> 生成时间 %s | 基准：%s（15%%反转确认切分、深度≥%d%%＝市场级事件） | "
         "指数为价格指数（非全收益）" % (date.today().isoformat(), bench_name, int(THRESH * 100)), "",
         "## 一、标的池与分类", "",
         "| 代码 | 名称 | 类别 | 跟踪指数(事件库) | 指数史(年) | 指数源 | 交易制度 | 特别标注 |",
         "|---|---|---|---|---|---|---|---|"]
    for r in pool_rows:
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["code"], r["name"], r["cat"], r["idx_disp"], r["idx_years"],
            r["idx_src_disp"], r["t0"], r["note"] or "-"))
    L.append("")
    L.append("> 事件切分口径：资产指数按 10% 反转确认切分；表中『恢复』指从谷底反弹≥10%"
             "的确认日，**不是收复前高**。若按『收复前高』口径，沪深300 自 2007 峰值至今"
             "只有一个未修复事件，多轮下跌会被吞并。")
    return "\n".join(L)


def render_market_events(mevts, participation):
    """第二章：市场级事件窗口 + 各窗口资产参与度。"""
    L = ["", "## 二、市场级事件（有效样本就这么多轮）", "",
         "沪深300 反转确认切分、深度≥15% 的下跌段。权益类深回撤大多聚集在这些窗口内，"
         "跨资产统计的独立样本数以这里为准：", "",
         "| # | 窗口(峰→反转确认) | 沪深300深度 | 窗口内指数最大回撤(参与度) |",
         "|---|---|---|---|"]
    for k, e in enumerate(mevts):
        parts = participation.get(k) or []
        n20 = sum(1 for _, d in parts if d <= -0.20)
        show = "、".join("%s(%s)" % (c, fmt_pct(d, sign=False, d=0))
                         for c, d in parts if d <= -0.15)[:90]
        L.append("| %d | %s → %s%s | %s | %d只≥20%%：%s |" % (
            k + 1, e["peak_date"], e["recovery_date"] or "至今",
            "" if e["recovery_date"] else " ⚠未确认见底",
            fmt_pct(e["depth"], sign=False), n20, show or "（样本外）"))
    L.append("")
    return "\n".join(L)


def render_asset(a, mevts):
    """第三章单资产段：回撤分布、最深事件(市场标签+PE分位)、MAE、对基准。"""
    L = ["---", "", "## %s %s（%s）— 指数层：%s" % (a["code"], a["name"], a["cat"], a["idx_disp"]), ""]
    if a["idx_src_flag"]:
        L.append("> ⚠ %s" % a["idx_src_flag"])
        L.append("")
    L.append("- 指数区间 %s ~ %s（%.1f年），年化 %s，当前距前高 %s" %
             (a["dates"][0], a["dates"][-1], a["years"], fmt_pct(a["cagr"]), fmt_pct(a["cur_dd"])))
    if a["cur_pe"] is not None:
        L.append("- 估值：PE %.1f，历史分位 %s（PE样本自 %s）" % (
            a["cur_pe"],
            "无" if a["cur_pe_pct"] is None else "%.0f%%" % (a["cur_pe_pct"] * 100),
            a["pe_since"] or "?"))
    L.append("- **最大回撤 %s**（%s→%s），溃疡指数 %.1f，Calmar %s" % (
        fmt_pct(a["mdd"]), a["mdd_peak"], a["mdd_trough"], a["ui"],
        "%.2f" % a["calmar"] if a["calmar"] is not None else "-"))
    L.append("")
    L.append("| 深度阈值 | 事件数 | 其中市场级 | 其中品种特有 | 历史水下天数占比 |")
    L.append("|---|---|---|---|---|")
    for t in DD_BINS:
        evs = [e for e in a["events"] if e["depth"] <= -t / 100]
        L.append("| ≥%d%% | %d | %d | %d | %s |" % (
            t, len(evs), sum(1 for e in evs if e["market"] == "市场级"),
            sum(1 for e in evs if e["market"] == "品种特有"),
            fmt_pct(a["bin_share"][t], sign=False, d=0)))
    L.append("")
    deep = sorted(a["events"], key=lambda e: e["depth"])[:5]
    L.append("最深 5 次（口径=10%反转确认切分）：")
    L.append("")
    L.append("| 峰值日 | 谷底日 | 深度 | 下跌(交易日) | 反弹确认 | 峰值PE分位 | 属性 |")
    L.append("|---|---|---|---|---|---|---|")
    for e in deep:
        L.append("| %s | %s | %s | %d | %s | %s | %s |" % (
            e["peak_date"], e["trough_date"], fmt_pct(e["depth"]), e["down_t"],
            e["recovery_date"] or "**未确认反弹**",
            ("%.0f%%" % (e["peak_pe_pct"] * 100)) if e.get("peak_pe_pct") is not None else "-",
            e["market"]))
    L.append("")
    mae = " / ".join(fmt_pct((a["mae_high"][h] or {}).get("med")) for h in (20, 60, 120, 250))
    L.append("**追高的代价（MAE）**：创新高日买入，20/60/120/250日内最差浮亏中位 = %s" % mae)
    L.append("")
    if a.get("bench"):
        b = a["bench"]
        L.append("与沪深300同期：相关 %.2f，β %s，同期回撤 %s vs %s → **%s**" % (
            b["corr"] if b["corr"] is not None else 0,
            "%.2f" % b["beta"] if b["beta"] is not None else "-",
            fmt_pct(b["mdd_e"]), fmt_pct(b["mdd_b"]), b["verdict"]))
        L.append("")
    if a["note"]:
        L.append("> 标的备注：%s" % a["note"])
        L.append("")
    return "\n".join(L)


def render_validation(rows):
    """第六章：执行验证层宽表 + 同指数 ETF 选择对比。"""
    L = ["", "## 六、ETF 执行验证层（指数规律能否落地变现）", "",
         "| 代码 | 类别 | 指数 | 覆盖(年) | 年化偏离% | 日度TE% | 相关 | β | 当前溢价 | 60日溢价中位 | 60日最大溢价 | 日均成交(亿) | 规模(亿) | 警示 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        warn = []
        if r["scale_now"] is not None and r["scale_now"] < 2:
            warn.append("迷你ETF，清盘风险")
        if r["liquidity_med"] is not None and r["liquidity_med"] < 0.3:
            warn.append("流动性差(冲击成本)")
        if r.get("premium_60d_max") is not None and r["premium_60d_max"] > 0.02:
            warn.append("溢价波动大")
        if r["te"] is not None and r["te"] > 5:
            warn.append("跟踪误差高")
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["code"], r["cat"], r.get("val_disp") or r["idx_disp"],
            "%.1f" % r["overlap_years"] if r["overlap_years"] else "-",
            "%.1f" % r["ann_dev"] if r["ann_dev"] is not None else "-",
            "%.1f" % r["te"] if r["te"] is not None else "-",
            "%.2f" % r["corr"] if r["corr"] is not None else "-",
            "%.2f" % r["beta"] if r["beta"] is not None else "-",
            fmt_pct(r["premium_now"], d=2), fmt_pct(r["premium_60d"], d=2),
            fmt_pct(r["premium_60d_max"], sign=False, d=2) if r.get("premium_60d_max") is not None else "-",
            "%.2f" % r["liquidity_med"] if r["liquidity_med"] is not None else "-",
            "%.1f" % r["scale_now"] if r["scale_now"] is not None else "-",
            "、".join(warn) or "-"))
    L.append("")
    L.append("> `年化偏离`= ETF年化 − 基准指数年化（重叠期）。**【全收益基准】行为 ETF累计净值 vs 指数全收益**"
             "（同含分红，剩余差异≈费率+跟踪能力）；**【价格基准】行含股息差，不可跨行直接比较**；"
             "QDII 价格基准另含溢价扰动。注意：累计净值为“单位净值+分红加总”口径，与全收益指数的"
             "“分红再投资”口径略有差异，长周期高分红品种的年化偏离会被低估约 0.3~1%。")
    # 同指数对比
    groups = OrderedDict()
    for r in rows:
        groups.setdefault(r["idx_disp"], []).append(r)
    for key, items in groups.items():
        if len(items) < 2:
            continue
        L.append("")
        L.append("**同指数 ETF 选择对比：%s**" % key)
        L.append("")
        L.append("| 代码 | 名称 | 年化偏离% | 日度TE% | 日均成交(亿) | 规模(亿) |")
        L.append("|---|---|---|---|---|---|")
        for r in items:
            L.append("| %s | %s | %s | %s | %s | %s |" % (
                r["code"], r["name"],
                "%.2f" % r["ann_dev"] if r["ann_dev"] is not None else "-",
                "%.1f" % r["te"] if r["te"] is not None else "-",
                "%.2f" % r["liquidity_med"] if r["liquidity_med"] is not None else "-",
                "%.1f" % r["scale_now"] if r["scale_now"] is not None else "-"))
        L.append("")
        L.append("> ⚠ 同指数对比时注意：两只 ETF 的行情序列若分红复权口径不同（部分基金行情源"
                 "『前复权』含分红、部分不含），年化偏离不可直接互比；本表更可靠的是 TE（日度）、"
                 "日均成交与规模。")
    return "\n".join(L)


def render_notices():
    """第七章：方法论警示十条（复权/幸存者偏差/预注册/多重比较/执行约束等）。"""
    txt = """
## 七、研究须知（方法论警示）

1. **复权**：ETF 价格取前复权；指数为官方收盘（价格指数）。分红不会被误判为暴跌。
2. **幸存者偏差（ETF版）**：清盘的多为规模小、深跌不回来的主题产品，正好不在样本里。
   本池主样本用长历史、大规模品种缓解；主题类结论天然偏乐观。
3. **指数自我净化**：指数定期调样，淘汰衰败公司、纳入成长公司，历史回撤比"拿着不动"的经历浅，
   指数事件库的规律用于 ETF 投资时同样偏乐观。
4. **选择性发布**：只有"成功"的主题才有指数和 ETF，指数版幸存者偏差。
5. **样本独立性**：权益类深回撤高度聚集于少数市场级事件（第二章），跨 ETF 汇总不增加有效样本。
   观测单位=日期（同日多资产先取中位）；轮=市场周期（事件 k 峰值→下一峰值，反弹期归同轮），
   只计日级样本 ≥{evmin} 天的轮；可信门槛 n_seg≥{thr} 且周期轮≥{thr2}（跨境/商品的年轮模式仅以
   段数判定）；可信判定按各窗口分别计算。天数 n 很大的格子（如宽基 M2×Y3 三千日）
   多为同一两轮熊市漫长水下期的重复观测，不是独立样本。
6. **前瞻收益口径**：主口径固定持有期（60/120/250 交易日），各窗口自行截断；
   信号日收盘确认、次日收盘入场；训练样本要求到期日≤2016-12-31（防窗口跨期泄漏）；
   "直到修复"含生存偏差，仅作辅助。
7. **预注册与多重比较**：二维表的档位边界、合并规则、可信门槛、训练/检验切分在看任何结果
   之前写死于配置（参数指纹 md5 见报告头与 out/预注册指纹.json，跨运行自动检测变更）。
   诚实声明：制定指纹前研究者已看过 v2 全样本结果，2017 年后的数据并非严格样本外；
   真正的检验靠指纹定稿后新产生的数据，建议定期追加运行并记录各格方向是否延续。
   12 格 × 3 窗口 × 多类别必然出现若干碰巧好看的格子，结论只采纳
   『训练/检验两期同号 + 各轮同号 + 该窗口可信 + 逻辑说得通』四者兼备的格子，其余按噪音处理。
   若多数格子不可信或不稳定，这本身就是结论：仅凭回撤深度择时信息量不足，回归风险管理定位。
8. **价格指数 vs 全收益**：红利类结论建议全收益指数复核；红利类二维表的超额列含
   约 -2~3%/年 的股息口径偏差（价格指数对价格指数）。
9. **执行约束**：T+0 品种（跨境/商品）有持续溢价与额度限制；科创/创业板标的±20%涨跌幅，
   极端日"规律给信号但无法按价成交"；涨跌停与折溢价都可能让指数层规律无法落地。
10. **历史最大回撤只是已发生的下限，不是未来上限。**

> 本报告为历史统计与风险刻画，不构成投资建议。
"""
    return txt.format(evmin=EV_MIN_DAYS, thr=MIN_SEG, thr2=MIN_EV)


# ------------------------------------------------------------------ 输出层
def write_outputs(analyses, report_rows, report, cell_data):
    """落盘全部产物 + 预注册指纹（与上次运行比对，参数变更打印警告）。"""
    md = os.path.join(OUT_DIR, "ETF回撤研究报告.md")
    open(md, "w", encoding="utf-8").write(report)
    fps = [md]
    fp = os.path.join(OUT_DIR, "回撤研究汇总.csv")
    with open(fp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["代码", "名称", "类别", "跟踪指数(事件库)", "指数年数", "指数年化", "最大回撤",
                    "当前回撤", "≥20%事件数", "其中市场级", "其中品种特有", "溃疡指数UI",
                    "Calmar", "PE历史分位", "与300相关", "定性", "ETF覆盖(年)", "年化偏离%",
                    "日度TE%", "β(对指数)", "当前溢价", "60日溢价中位", "日均成交(亿)",
                    "最新规模(亿)", "备注"])
        for r in report_rows:
            w.writerow([r["code"], r["name"], r["cat"], r["idx_disp"], r["idx_years"],
                        "%.1f%%" % (r["cagr"] * 100), "%.1f%%" % (r["mdd"] * 100),
                        "%.1f%%" % (r["cur_dd"] * 100), r["n20"], r["n_mkt"], r["n_idio"],
                        "%.1f" % r["ui"], "%.2f" % r["calmar"] if r["calmar"] is not None else "",
                        ("%.0f%%" % (r["cur_pe_pct"] * 100)) if r["cur_pe_pct"] is not None else "",
                        "%.2f" % r["corr"] if r["corr"] is not None else "", r["verdict"],
                        "%.1f" % r["overlap_years"] if r["overlap_years"] else "",
                        "%.1f" % r["ann_dev"] if r["ann_dev"] is not None else "",
                        "%.1f" % r["te"] if r["te"] is not None else "",
                        "%.2f" % r["beta"] if r["beta"] is not None else "",
                        "%.2f%%" % (r["premium_now"] * 100) if r["premium_now"] is not None else "",
                        "%.2f%%" % (r["premium_60d"] * 100) if r["premium_60d"] is not None else "",
                        "%.2f" % r["liquidity_med"] if r["liquidity_med"] is not None else "",
                        "%.1f" % r["scale_now"] if r["scale_now"] is not None else "",
                        r["note"]])
    fps.append(fp)
    for a in analyses:
        fp = os.path.join(OUT_DIR, "回撤事件_%s.csv" % a["code"])
        with open(fp, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["指数", "峰值日", "谷底日", "深度%", "下跌交易日", "反弹确认日",
                        "反弹历时(交易日)", "是否确认反弹", "属性", "市场事件序号", "峰值PE分位"])
            for e in sorted(a["events"], key=lambda x: x["peak_date"]):
                w.writerow([a["idx_disp"], e["peak_date"], e["trough_date"],
                            "%.1f" % (e["depth"] * 100), e["down_t"],
                            e["recovery_date"] or "", e["up_t"] if e["up_t"] is not None else "",
                            "是" if e["recovery_date"] else "否", e["market"],
                            (e["ev_id"] + 1) if e.get("ev_id") is not None else "",
                            ("%.0f%%" % (e["peak_pe_pct"] * 100)) if e.get("peak_pe_pct") is not None else ""])
        fps.append(fp)
    fp = os.path.join(OUT_DIR, "条件样本明细.csv")
    with open(fp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["代码", "日期", "当时回撤%", "资产回撤档Y", "市场状态档X", "轮",
                    "所在段(资产内)"] +
                   sum([["{}日收益%".format(h), "{}日超额%".format(h),
                         "{}日训练期".format(h)] for h in FWD_HORIZONS], []))
        for a in analyses:
            for s in a["samples2d"]:
                cells = []
                for h in FWD_HORIZONS:
                    x = s["h"][h]
                    cells += ["%.2f" % (x[0] * 100) if x else "",
                              "%.2f" % (x[1] * 100) if x and x[1] is not None else "",
                              "是" if x and s["tr_h"][h] else "否"]
                w.writerow([a["code"], s["date"], s["depth"], s["yi"], s["xi"],
                            s["cyc"], s["seg"]] + cells)
    fps.append(fp)
    # 二维格子明细（按窗口逐行，含各自段/轮数与可信判定）
    fp = os.path.join(OUT_DIR, "二维格子明细.csv")
    with open(fp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["类别", "资产池", "状态X", "回撤档Y", "状态", "窗口",
                    "n天", "段数", "轮数", "年轮模式", "轮门槛",
                    "窗口可信", "中位%", "25%分位%", "胜率%", "超额中位%", "超额n",
                    "各轮中位最小%", "各轮中位最大%", "同号比例", "多数方向",
                    "训练期中位%(n)", "检验期中位%(n)"])
        for cat, info in cell_data["cats"].items():
            reps = "+".join(a["code"] for a in info["reps"])
            for e in info["entries"]:
                cst = cell_stats(e["rows"], e.get("cal"))
                for h in FWD_HORIZONS:
                    x = cst[h]
                    w.writerow([cat, reps, e["lx"], e["ly"], e["status"], "%d日" % h,
                                x["n"], x["n_seg"], x["n_ev"],
                                "是" if x["year_mode"] else "否",
                                x["ev_need"] if x["ev_need"] is not None else "仅段数",
                                "是" if window_trust(x) else "否",
                                "%.1f" % (x["med"] * 100) if x["med"] is not None else "",
                                "%.1f" % (x["q25"] * 100) if x["q25"] is not None else "",
                                "%.0f" % (x["win"] * 100) if x["win"] is not None else "",
                                "%.1f" % (x["exm"] * 100) if x["exm"] is not None else "",
                                x["ex_n"],
                                "%.1f" % (x["cyc_min"] * 100) if x["cyc_min"] is not None else "",
                                "%.1f" % (x["cyc_max"] * 100) if x["cyc_max"] is not None else "",
                                "%.2f" % x["same_ratio"] if x["same_ratio"] is not None else "",
                                {True: "+", False: "-", None: ""}[x["maj_pos"]],
                                ("%.1f(%d)" % (x["trn"] * 100, x["trn_n"])) if x["trn"] is not None else "",
                                ("%.1f(%d)" % (x["tst"] * 100, x["tst_n"])) if x["tst"] is not None else ""])
    fps.append(fp)
    # 预注册指纹
    fp = os.path.join(OUT_DIR, "预注册指纹.json")
    prev = {}
    try:
        prev = json.load(open(fp, encoding="utf-8"))
    except Exception:
        pass
    import hashlib
    md5 = hashlib.md5(json.dumps(PRE_PARAMS, sort_keys=True).encode()).hexdigest()
    if prev.get("md5") and prev["md5"] != md5:
        print("\n[警告] 预注册参数与上次运行不一致！本次=%s 上次=%s\n  本次: %s\n  上次: %s" %
              (md5[:8], prev["md5"][:8], json.dumps(PRE_PARAMS, ensure_ascii=False, sort_keys=True),
               json.dumps(prev.get("params", {}), ensure_ascii=False)))
    json.dump(dict(md5=md5, params=PRE_PARAMS,
                   updated=date.today().isoformat()),
              open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    fps.append(fp)
    return fps


# ------------------------------------------------------------------ 主流程
def main():
    """主流程：基准加载 -> 逐资产(指数层+ETF验证) -> 二维表统计与渲染 -> 产物落盘。"""
    ap = argparse.ArgumentParser(description="ETF 回撤研究 v3.5（规则冻结版）：指数事件库 + 预注册二维条件表 + ETF 执行验证")
    ap.add_argument("codes", nargs="*", help="ETF 代码；缺省跑整个标的池")
    ap.add_argument("--start", default="20100101", help="ETF 行情起始日")
    ap.add_argument("--index-start", default="20050101", help="指数事件库起始日")
    ap.add_argument("--no-cache", action="store_true")
    args = ap.parse_args()
    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    use_cache = not args.no_cache

    pool = [a for a in POOL if not args.codes or a["code"] in set(args.codes)]
    if not pool:
        raise SystemExit("未匹配到标的池成员")

    print("加载基准指数 %s ..." % BENCH_INDEX["name"])
    bds, bcs, _, _bmeta = fetch_index_cs(BENCH_INDEX["code"], args.index_start)
    bench = dict(dates=bds, closes=bcs, dd=drawdown_series(bcs))
    mevts = market_events(bench)
    print("  市场级事件 %d 轮（15%%反转确认、深度≥15%%）" % len(mevts))

    analyses, report_rows = [], []
    for ass in pool:
        code, cat = ass["code"], ass["cat"]
        print("处理 %s %s ..." % (code, ass["name"]))
        bars, _src, adjusted = load_etf(code, args.start, use_cache)
        fmeta = fetch_fund_meta(code)
        idx = load_index(ass, args.index_start, args.start, use_cache)
        idx_flag = ""
        acnav = fmeta.get("acnav") or {}
        if idx is None:
            # 跨境/商品：无公开指数源。优先用累计净值代指（等价全收益，
            # 免疫份额拆分/分红；曾有 qfq 漏复权拆分造成-85%假回撤的教训）
            clean_ac = {k: v for k, v in acnav.items() if v and v > 0.01}
            if len(clean_ac) > 120:
                ds = sorted(clean_ac)
                idx = dict(dates=ds, closes=[clean_ac[k] for k in ds], pes=[],
                           name=ass["name"] + "(累计净值)", src="累计净值(等价全收益)")
                idx_flag = ("无公开指数源，用基金累计净值代指：等价全收益口径，"
                            "免疫份额拆分与分红；但含净值折溢价影响，样本即基金史")
            elif adjusted:
                idx = dict(dates=[b.date for b in bars], closes=[b.close for b in bars],
                           pes=[], name=ass["name"], src="ETF自身价格(前复权)")
                idx_flag = "无公开指数源且无净值数据，用 ETF 自身价格代指，历史较短"
            else:
                idx = dict(dates=[b.date for b in bars], closes=[b.close for b in bars],
                           pes=[], name=ass["name"], src="ETF自身价格(不复权)")
                idx_flag = "价格未复权且无净值修正，分红/拆分可能被误计为回撤，慎用"
        elif not adjusted:
            # 有指数源 asset：正常；但不会到这里（adjusted 属 ETF 层）
            pass
        if idx is not None and len(idx["dates"]) < 500:
            idx_flag = (idx_flag + "；" if idx_flag else "") + "指数历史较短，统计不稳，仅参考"
        ia = analyze_index(idx)
        ia.update(code=code, name=ass["name"], cat=cat, note=ass["note"] or "",
                  idx_disp="%s(%s)" % (idx["name"], ass["idx"][1] if ass["idx"] else "代指"),
                  idx_src_flag=idx_flag, idx_years="%.1f" % ia["years"],
                  idx_src_disp=idx["src"])
        ia["events"] = classify_events(ia["events"], mevts)
        ia["bench"] = bench_compare(ia["dates"], ia["closes"], bench)
        ia["idx_code"] = ass["idx"][1] if ass["idx"] else "self:" + code
        # 跨境/商品：不用沪深300 的状态/事件/超额，轮按自然年
        ia["samples2d"] = build_2d_samples(ia, bench, mevts,
                                            bench_use=cat not in ("跨境QDII", "商品"))

        # 执行验证基准：优先全收益指数（能拿到时），否则事件库指数（价格）
        tr = try_full_return(ass, args.index_start)
        val = validate_etf(bars, tr or idx, fmeta)
        val_disp = ia["idx_disp"] + ("【全收益基准】" if tr else "【价格基准】")

        report_rows.append(dict(
            code=code, name=ass["name"], cat=cat, idx_disp=ia["idx_disp"],
            idx_years=ia["idx_years"], idx_src_disp=ia["idx_src_disp"], t0=exe_note(cat),
            note=ass["note"] or "", years=ia["years"], cagr=ia["cagr"], mdd=ia["mdd"],
            ui=ia["ui"], calmar=ia["calmar"], cur_dd=ia["cur_dd"], n20=ia["bin_counts"][20],
            n_mkt=sum(1 for e in ia["events"] if e["market"] == "市场级" and e["depth"] <= -0.20),
            n_idio=sum(1 for e in ia["events"] if e["market"] == "品种特有" and e["depth"] <= -0.20),
            cur_pe_pct=ia["cur_pe_pct"],
            corr=(ia["bench"] or {}).get("corr"), verdict=(ia["bench"] or {}).get("verdict", ""),
            overlap_years=val["overlap_years"], ann_dev=val["ann_dev"], te=val["te"],
            beta=val["beta"], corr_etf=val["corr"], val_disp=val_disp,
            premium_now=val["premium_now"], premium_60d=val["premium_60d"],
            premium_60d_max=val["premium_60d_max"],
            liquidity_med=val["liquidity_med"], scale_now=val["scale_now"]))
        analyses.append(ia)

    participation = {}
    for k, e in enumerate(mevts):
        lst = []
        for ia in analyses:
            dd_in = [x for d, x in zip(ia["dates"], ia["dd"]) if e["peak_date"] <= d <= e["end"]]
            if dd_in:
                lst.append((ia["code"], min(dd_in)))
        participation[k] = sorted(lst, key=lambda t: t[1])

    cell_data = compute_2d(analyses, bench, mevts)
    # ZigZag 阈值敏感性：只数事件数
    import hashlib
    sens = []
    for r_ in ZZ_SENS:
        evs = [e for e in zigzag_events(bench["dates"], bench["closes"], r_)
               if e["depth"] <= -THRESH]
        sens.append((r_, len(evs)))
    pre_md5 = hashlib.md5(json.dumps(PRE_PARAMS, sort_keys=True).encode()).hexdigest()

    pool_rows = report_rows
    report_parts = [
        render_intro(pool_rows, "%s(%s)" % (BENCH_INDEX["name"], BENCH_INDEX["code"])),
        render_market_events(mevts, participation),
        "## 三、各资产指数层分析",
    ]
    for ia in analyses:
        report_parts.append(render_asset(ia, mevts))
    report_parts.append("\n> **预注册参数指纹**：`%s`（参数详见 out/预注册指纹.json；"
                        "若与历史运行不一致，脚本会在输出时打印变更警告）。注意：研究者"
                        "在制定本指纹前已看过 v2 全样本结果，严格意义上的样本外只有"
                        "指纹定稿之后新产生的数据；真正的验证靠后续定期追加运行、看"
                        "各格方向是否延续。" % pre_md5[:12])
    report_parts.append(render_dist_section(cell_data))
    report_parts.append(render_2d_section(cell_data, mevts, sens))
    report_parts.append(render_validation(report_rows))
    report_parts.append(render_notices())
    report = "\n".join(report_parts)

    print("\n" + "=" * 72 + "\n" + report)
    fps = write_outputs(analyses, report_rows, report, cell_data)
    print("\n已输出:")
    for fp in fps:
        print("  " + fp)


if __name__ == "__main__":
    main()
