import os
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import akshare as ak
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

ROOT = Path('/workspaces/TASK-1-688235.SH')
OUTPUT_DIR = ROOT / 'output'
OUTPUT_DIR.mkdir(exist_ok=True)

SYMBOL = '688235'
START_DATE = '20250701'
END_DATE = '20260701'


def fetch_data():
    df = ak.stock_zh_a_hist(symbol=SYMBOL, period='daily', start_date=START_DATE, end_date=END_DATE, adjust='qfq')
    if df.empty:
        raise RuntimeError('No data returned from AkShare')
    df = df.copy()
    df['日期'] = pd.to_datetime(df['日期'])
    df = df.sort_values('日期').reset_index(drop=True)
    df.rename(columns={
        '日期': 'date',
        '股票代码': 'ts_code',
        '开盘': 'open',
        '收盘': 'close',
        '最高': 'high',
        '最低': 'low',
        '成交量': 'volume',
        '成交额': 'amount',
        '振幅': 'amplitude',
        '涨跌幅': 'pct_chg',
        '涨跌额': 'change',
        '换手率': 'turnover_rate',
    }, inplace=True)
    df['ts_code'] = df['ts_code'].astype(str)
    return df


def compute_summary(df):
    close = df['close'].astype(float)
    ret = close.pct_change().dropna()
    max_drawdown = 1 - (close / close.cummax()).dropna()
    summary = {
        'start_date': df['date'].iloc[0].strftime('%Y-%m-%d'),
        'end_date': df['date'].iloc[-1].strftime('%Y-%m-%d'),
        'start_close': round(float(close.iloc[0]), 2),
        'end_close': round(float(close.iloc[-1]), 2),
        'max_close': round(float(close.max()), 2),
        'min_close': round(float(close.min()), 2),
        'total_return_pct': round(float((close.iloc[-1] / close.iloc[0] - 1) * 100), 2),
        'max_drawdown_pct': round(float(max_drawdown.max() * 100), 2),
        'avg_daily_return_pct': round(float(ret.mean() * 100), 4),
        'volatility_pct': round(float(ret.std() * np.sqrt(252) * 100), 2),
        'trading_days': int(len(df)),
    }
    return summary


def plot_close(df):
    plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS', 'DejaVu Sans']
    plt.rcParams['axes.unicode_minus'] = False
    fig, ax = plt.subplots(figsize=(12, 6), dpi=180)
    ax.plot(df['date'], df['close'], color='#1f77b4', linewidth=1.7, label='收盘价')
    ax.set_title('百济神州（688235.SH）每日收盘价走势', fontsize=12)
    ax.set_xlabel('日期')
    ax.set_ylabel('收盘价（元）')
    ax.grid(True, linestyle='--', alpha=0.35)
    ax.legend(loc='upper left')
    fig.autofmt_xdate(rotation=45)
    fig.tight_layout()
    out_path = OUTPUT_DIR / '688235_close_chart.png'
    fig.savefig(out_path, bbox_inches='tight')
    plt.close(fig)
    return out_path


def save_csv(df):
    out_path = OUTPUT_DIR / '688235_daily_data.csv'
    df.to_csv(out_path, index=False)
    return out_path


def build_report(df, summary, chart_path):
    doc = Document()
    style = doc.styles['Normal']
    style.font.name = '宋体'
    style._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    style.font.size = Pt(10.5)
    style.paragraph_format.line_spacing = 1.5
    style.paragraph_format.space_after = Pt(0)

    for style_name in ['Heading 1', 'Heading 2', 'Heading 3']:
        s = doc.styles[style_name]
        s.font.name = '宋体'
        s._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run('百济神州（688235.SH）2025年7月1日至2026年7月1日股票分析报告')
    run.font.size = Pt(16)
    run.font.name = '宋体'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    title.paragraph_format.space_after = Pt(12)

    meta = doc.add_paragraph()
    meta.add_run(f'数据来源：AkShare公开行情数据；统计区间：{summary["start_date"]}至{summary["end_date"]}；交易日数：{summary["trading_days"]}天。')
    meta.paragraph_format.line_spacing = 1.5
    meta.paragraph_format.space_after = Pt(6)

    doc.add_paragraph('一、市场概况').style = 'Heading 1'
    p1 = doc.add_paragraph()
    p1.add_run(
        '在本统计窗口中，百济神州（688235.SH）呈现出明显的“先抬升后回落、波动加大的”特征。'
        f'截至{summary["end_date"]}，收盘价为{summary["end_close"]}元，较{summary["start_date"]}的{summary["start_close"]}元累计上涨{summary["total_return_pct"]}%，'
        f'期间最高收盘价触及{summary["max_close"]}元，最低收盘价为{summary["min_close"]}元。'
    )
    p1.paragraph_format.line_spacing = 1.5
    p1.paragraph_format.space_after = Pt(6)

    doc.add_paragraph('二、价格走势与关键指标').style = 'Heading 1'
    p2 = doc.add_paragraph()
    p2.add_run(
        '图1展示了股票在观察期内的每日收盘价走势。从曲线看，价格在2025年下半年先有较强上行，随后在2026年初出现明显回调，后续虽有反弹，但整体仍然保持较高波动性。'
    )
    p2.paragraph_format.line_spacing = 1.5
    p2.paragraph_format.space_after = Pt(6)

    doc.add_picture(str(chart_path), width=Inches(6.2))
    fig_caption = doc.add_paragraph()
    fig_caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fig_run = fig_caption.add_run('图1：百济神州（688235.SH）2025年7月1日至2026年7月1日每日收盘价走势')
    fig_run.font.size = Pt(10.5)
    fig_run.font.name = '宋体'
    fig_run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    fig_caption.paragraph_format.space_after = Pt(8)

    table = doc.add_table(rows=1, cols=2)
    table.style = 'Table Grid'
    hdr = table.rows[0].cells
    hdr[0].text = '指标'
    hdr[1].text = '数值'
    rows = [
        ('起始收盘价', f"{summary['start_close']}元"),
        ('截至收盘价', f"{summary['end_close']}元"),
        ('区间最高收盘价', f"{summary['max_close']}元"),
        ('区间最低收盘价', f"{summary['min_close']}元"),
        ('区间累计涨幅', f"{summary['total_return_pct']}%"),
        ('最大回撤', f"{summary['max_drawdown_pct']}%"),
        ('平均日收益率', f"{summary['avg_daily_return_pct']}%"),
        ('年化波动率', f"{summary['volatility_pct']}%"),
    ]
    for idx, (name, val) in enumerate(rows, start=1):
        row_cells = table.add_row().cells
        row_cells[0].text = name
        row_cells[1].text = val

    table_paragraph = doc.add_paragraph()
    table_paragraph.paragraph_format.space_before = Pt(6)
    table_paragraph.paragraph_format.space_after = Pt(6)

    doc.add_paragraph('三、投资解读').style = 'Heading 1'
    p3 = doc.add_paragraph()
    p3.add_run(
        '从量化指标看，区间累计涨幅达到'
        f'{summary["total_return_pct"]}%，说明股票在该年度窗口内整体具备较强的上行弹性；但同时，最大回撤为{summary["max_drawdown_pct"]}%和年化波动率约{summary["volatility_pct"]}%，也表明其风险偏高。'
        '这意味着该股更适合偏激进型投资者关注，尤其是在市场情绪改善、资金面较为宽松的情境下，若出现持续放量突破，或许具备进一步上涨的空间。'
        '不过，若后续估值和基本面出现承压，价格也容易受到快速回调的影响。'
    )
    p3.paragraph_format.line_spacing = 1.5
    p3.paragraph_format.space_after = Pt(6)

    doc.add_paragraph('四、结论').style = 'Heading 1'
    p4 = doc.add_paragraph()
    p4.add_run(
        '综合来看，百济神州在该观察期内展现出较强的短期上涨动能，但波动率与回撤水平也较高。若投资者关注该股，建议以“动态跟踪、控制仓位、关注关键阻力位和资金流向”为主，避免盲目追高。'
    )
    p4.paragraph_format.line_spacing = 1.5

    out_path = OUTPUT_DIR / '688235_stock_analysis_report.docx'
    doc.save(out_path)
    return out_path


def main():
    df = fetch_data()
    summary = compute_summary(df)
    csv_path = save_csv(df)
    chart_path = plot_close(df)
    report_path = build_report(df, summary, chart_path)
    print('CSV:', csv_path)
    print('CHART:', chart_path)
    print('REPORT:', report_path)
    print('SUMMARY:', summary)


if __name__ == '__main__':
    main()
