#!/usr/bin/env python3
"""按组织维度生成人效报告。

输入: CSV，列为 组织,业务收入,利润,人力成本,人数
输出: Markdown 或 HTML 报告，含人效核心指标与组织对比。

所有原始数据来自人工提供，本脚本仅做计算与排版，不抓取任何系统数据。
"""
import argparse
import csv
import sys
from pathlib import Path


def _num(v):
    """把字符串转为 float，去掉千分位逗号与空白；空值返回 0.0。"""
    if v is None:
        return 0.0
    s = str(v).strip().replace(",", "")
    if s == "":
        return 0.0
    return float(s)


def read_rows(path):
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        required = {"组织", "业务收入", "人力成本", "人数"}
        missing = required - set(h.strip() for h in reader.fieldnames or [])
        if missing:
            sys.exit(f"输入缺少必需列: {', '.join(sorted(missing))}")
        for r in reader:
            rows.append({
                "org": (r.get("组织") or "").strip(),
                "revenue": _num(r.get("业务收入")),
                "profit": _num(r.get("利润")),
                "cost": _num(r.get("人力成本")),
                "headcount": _num(r.get("人数")),
            })
    return rows


def safe_div(a, b):
    return a / b if b else None


def fmt(v, unit="", pct=False):
    if v is None:
        return "N/A"
    if pct:
        return f"{v * 100:.1f}%"
    if abs(v) >= 1000:
        return f"{v:,.0f}{unit}"
    return f"{v:,.2f}{unit}"


def compute(rows, total_profit):
    out = []
    for r in rows:
        hc, rev, cost, profit = r["headcount"], r["revenue"], r["cost"], r["profit"]
        out.append({
            **r,
            "rev_per_head": safe_div(rev, hc),
            "profit_per_head": safe_div(profit, hc),
            "cost_per_head": safe_div(cost, hc),
            "cost_ratio": safe_div(cost, rev),
            "roi": safe_div(rev, cost),
            "profit_contrib": safe_div(profit, total_profit),
        })
    return out


def build_markdown(data, totals, period, unit, basis, prev_map=None):
    L = []
    L.append(f"# 人效分析报告（{period}）\n")
    L.append(f"> 口径：{'营业收入' if basis == 'revenue' else '利润'}　|　单位：{unit}　|　数据来源：人工提供\n")

    # 汇总
    L.append("## 一、整体概览\n")
    L.append(f"- 组织数：{len(data)}")
    L.append(f"- 总人数：{fmt(totals['headcount'])} 人")
    L.append(f"- 总业务收入：{fmt(totals['revenue'], unit)}")
    L.append(f"- 总利润：{fmt(totals['profit'], unit)}")
    L.append(f"- 总人力成本：{fmt(totals['cost'], unit)}")
    L.append(f"- 整体人均营收：{fmt(safe_div(totals['revenue'], totals['headcount']), unit)}")
    L.append(f"- 整体人力成本率：{fmt(safe_div(totals['cost'], totals['revenue']), pct=True)}")
    L.append(f"- 整体人力投产比(ROI)：{fmt(safe_div(totals['revenue'], totals['cost']))}\n")

    # 明细表
    L.append("## 二、各组织人效明细\n")
    L.append("| 组织 | 人数 | 业务收入 | 利润 | 人力成本 | 人均营收 | 人均利润 | 人均人力成本 | 人力成本率 | 投产比ROI | 利润贡献度 |")
    L.append("|------|-----:|------:|----:|------:|------:|------:|------:|------:|------:|------:|")
    for d in data:
        L.append(
            f"| {d['org']} | {fmt(d['headcount'])} | {fmt(d['revenue'], unit)} | "
            f"{fmt(d['profit'], unit)} | {fmt(d['cost'], unit)} | {fmt(d['rev_per_head'], unit)} | "
            f"{fmt(d['profit_per_head'], unit)} | {fmt(d['cost_per_head'], unit)} | "
            f"{fmt(d['cost_ratio'], pct=True)} | {fmt(d['roi'])} | {fmt(d['profit_contrib'], pct=True)} |"
        )
    L.append("")

    # 排名
    key = "rev_per_head" if basis == "revenue" else "profit_per_head"
    ranked = sorted([d for d in data if d[key] is not None], key=lambda x: x[key], reverse=True)
    if ranked:
        L.append(f"## 三、人效排名（按{'人均营收' if basis == 'revenue' else '人均利润'}）\n")
        for i, d in enumerate(ranked, 1):
            L.append(f"{i}. **{d['org']}** — {fmt(d[key], unit)}/人")
        L.append("")

    # 环比
    if prev_map:
        L.append("## 四、环比变化\n")
        L.append("| 组织 | 人均营收(本期) | 人均营收(上期) | 变化 |")
        L.append("|------|------:|------:|------:|")
        for d in data:
            prev = prev_map.get(d["org"])
            cur = d["rev_per_head"]
            if prev and cur is not None:
                prev_rph = safe_div(prev["revenue"], prev["headcount"])
                chg = safe_div(cur - prev_rph, prev_rph) if prev_rph else None
                L.append(f"| {d['org']} | {fmt(cur, unit)} | {fmt(prev_rph, unit)} | {fmt(chg, pct=True)} |")
        L.append("")

    L.append("## 五、分析与建议\n")
    L.append("> 以下为占位，请结合业务实际由分析者补充洞察（人效高低归因、成本率预警、成本中心与利润中心平衡建议等）。\n")
    return "\n".join(L)


def to_html(md_text):
    # 极简包裹，便于直接在浏览器查看；正式排版建议另用工具
    body = md_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>人效分析报告</title>"
        "<style>body{font-family:sans-serif;max-width:1000px;margin:40px auto;line-height:1.6}"
        "pre{white-space:pre-wrap}</style></head><body><pre>"
        + body + "</pre></body></html>"
    )


def main():
    ap = argparse.ArgumentParser(description="按组织生成人效报告")
    ap.add_argument("--input", required=True, help="输入 CSV: 组织,业务收入,利润,人力成本,人数")
    ap.add_argument("--prev", help="上期 CSV，用于环比")
    ap.add_argument("--period", default="本期", help="报告周期，如 2026年Q1")
    ap.add_argument("--unit", default="元", help="金额单位")
    ap.add_argument("--basis", choices=["revenue", "profit"], default="revenue", help="人效口径")
    ap.add_argument("--format", choices=["md", "html"], default="md")
    ap.add_argument("--output", required=True, help="输出文件路径")
    args = ap.parse_args()

    rows = read_rows(args.input)
    if not rows:
        sys.exit("输入无有效数据行")

    totals = {
        "headcount": sum(r["headcount"] for r in rows),
        "revenue": sum(r["revenue"] for r in rows),
        "profit": sum(r["profit"] for r in rows),
        "cost": sum(r["cost"] for r in rows),
    }
    data = compute(rows, totals["profit"])

    prev_map = None
    if args.prev:
        prev_map = {r["org"]: r for r in read_rows(args.prev)}

    md = build_markdown(data, totals, args.period, args.unit, args.basis, prev_map)
    content = md if args.format == "md" else to_html(md)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
    print(f"报告已生成: {out}")
    print(f"组织数: {len(data)} | 总人数: {fmt(totals['headcount'])} | "
          f"整体人力成本率: {fmt(safe_div(totals['cost'], totals['revenue']), pct=True)}")


if __name__ == "__main__":
    main()
