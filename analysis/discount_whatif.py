# -*- coding: utf-8 -*-
"""
折扣策略测算（what-if）：如果把高折扣封顶，总利润和利润率会变成多少
  1. 现状：清洗后订单明细的总销售额、总利润、利润率
  2. 情景 A（折扣封顶）：折扣高于上限的行按上限重算，数量不变
       原价收入 = 销售额 / (1 - 折扣)
       新销售额 = 原价收入 × (1 - 上限)
       成本     = 销售额 - 利润
       新利润   = 新销售额 - 成本
     上限分别取 20% 和 30%
  3. 情景 B：折扣 ≥ 40% 的行带来的亏损（负利润之和），占全部亏损的比例
假设：静态测算，数量不随价格变化。实际提价后销量会下降，所以情景 A 是利润改善的上限
只读清洗后的明细，不改动实验脚本和结果
运行：python analysis/discount_whatif.py  （需先运行 src/step1_preprocess.py；--data 可指定其他明细文件）
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from config import PROCESSED_DIR  # noqa: E402

CAPS = (0.20, 0.30)       # 情景 A 的折扣上限
DEEP_DISCOUNT = 0.40      # 情景 B 的高折扣门槛
OUT_FILE = Path(__file__).resolve().parent / "discount_whatif_results.md"


def totals(sales, profit):
    s, p = sales.sum(), profit.sum()
    return {"销售额": s, "利润": p, "利润率": p / s}


def cap_discount(df, cap):
    """折扣高于 cap 的行按 cap 重算销售额和利润，数量和成本不变"""
    hit = df["折扣"] > cap
    list_rev = df["销售额"] / (1 - df["折扣"])
    cost = df["销售额"] - df["利润"]
    new_sales = df["销售额"].where(~hit, list_rev * (1 - cap))
    new_profit = df["利润"].where(~hit, new_sales - cost)
    return new_sales, new_profit, int(hit.sum())


def deep_discount_loss(df, threshold=DEEP_DISCOUNT):
    loss = df["利润"].where(df["利润"] < 0, 0)
    deep = loss[df["折扣"] >= threshold]
    return {"行数": int((deep < 0).sum()), "亏损额": deep.sum(), "全部亏损": loss.sum(),
            "占比": deep.sum() / loss.sum()}


def wan(x):
    return f"{x / 1e4:,.2f}"


def to_markdown(base, scenarios, loss, n_rows):
    lines = [
        "# 折扣策略测算结果",
        "",
        f"数据：清洗后订单明细 {n_rows} 行（2021–2024），金额单位：万元。由 `analysis/discount_whatif.py` 生成。",
        "",
        "## 情景 A：折扣封顶",
        "",
        "| 情景 | 调整行数 | 总销售额 | 总利润 | 利润率 | 利润率变化 | 利润变化 |",
        "|---|---|---|---|---|---|---|",
        f"| 现状 | 0 | {wan(base['销售额'])} | {wan(base['利润'])} | {base['利润率']:.2%} | — | — |",
    ]
    for cap, r, n in scenarios:
        lines.append(
            f"| 折扣封顶 {cap:.0%} | {n} | {wan(r['销售额'])} | {wan(r['利润'])} | {r['利润率']:.2%} "
            f"| {(r['利润率'] - base['利润率']) * 100:+.2f} 个百分点 | {wan(r['利润'] - base['利润'])}"
            f"（{r['利润'] / base['利润'] - 1:+.1%}） |")
    lines += [
        "",
        f"## 情景 B：折扣 ≥ {DEEP_DISCOUNT:.0%} 的亏损",
        "",
        "| 指标 | 数值 |",
        "|---|---|",
        f"| 亏损行数（折扣 ≥ {DEEP_DISCOUNT:.0%} 且利润 < 0） | {loss['行数']} |",
        f"| 这些行的亏损额 | {wan(loss['亏损额'])} |",
        f"| 全部亏损额（所有利润 < 0 的行） | {wan(loss['全部亏损'])} |",
        f"| 占全部亏损的比例 | {loss['占比']:.1%} |",
        "",
        "## 假设",
        "",
        "- 静态测算：只按公式重算价格，数量保持不变，不考虑提价后销量下降、客户流失等反应",
        "- 成本 = 销售额 − 利润，视为与折扣无关",
        "- 因为数量不变，情景 A 的利润改善是上限，实际效果会更小",
        "- 数据是公开的模拟数据，结果用来说明分析方法，不代表真实企业",
        "",
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="折扣策略测算")
    ap.add_argument("--data", type=Path, default=PROCESSED_DIR / "orders_clean.csv",
                    help="清洗后的订单明细（step1_preprocess.py 的输出）")
    args = ap.parse_args()

    df = pd.read_csv(args.data, encoding="utf-8-sig", usecols=["销售额", "折扣", "利润"])
    base = totals(df["销售额"], df["利润"])
    scenarios = []
    for cap in CAPS:
        s, p, n = cap_discount(df, cap)
        scenarios.append((cap, totals(s, p), n))
    loss = deep_discount_loss(df)

    md = to_markdown(base, scenarios, loss, len(df))
    OUT_FILE.write_text(md, encoding="utf-8")
    print(md)
    print(f"结果已保存：{OUT_FILE}")


if __name__ == "__main__":
    main()
