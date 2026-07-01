import json
import re
from pathlib import Path
from datetime import datetime

import akshare as ak
import numpy as np
import pandas as pd

ROOT = Path('/workspaces/TASK-1-688235.SH')
OUTPUT_DIR = ROOT / 'output'
OUTPUT_DIR.mkdir(exist_ok=True)

SYMBOL = '688235'
SYMBOL_EM = '688235.SH'
SYMBOL_REPORT = 'sh688235'
START_DATE = '20250701'
END_DATE = '20260701'


def safe_text(value):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ''
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.strftime('%Y-%m-%d')
    return str(value)


def fetch_daily():
    if (OUTPUT_DIR / '688235_daily_data.csv').exists():
        df = pd.read_csv(OUTPUT_DIR / '688235_daily_data.csv')
    else:
        df = ak.stock_zh_a_hist(symbol=SYMBOL, period='daily', start_date=START_DATE, end_date=END_DATE, adjust='qfq')
        df.to_csv(OUTPUT_DIR / '688235_daily_data.csv', index=False)
    df = df.copy()

    rename_map = {
        '日期': 'date', 'date': 'date',
        '股票代码': 'ts_code', 'ts_code': 'ts_code',
        '开盘': 'open', 'open': 'open',
        '收盘': 'close', 'close': 'close',
        '最高': 'high', 'high': 'high',
        '最低': 'low', 'low': 'low',
        '成交量': 'volume', 'volume': 'volume',
        '成交额': 'amount', 'amount': 'amount',
        '振幅': 'amplitude', 'amplitude': 'amplitude',
        '涨跌幅': 'pct_chg', 'pct_chg': 'pct_chg',
        '涨跌额': 'change', 'change': 'change',
        '换手率': 'turnover_rate', 'turnover_rate': 'turnover_rate',
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
    if 'date' not in df.columns:
        raise ValueError('Missing date column in stock data')

    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date').reset_index(drop=True)
    for col in ['open', 'close', 'high', 'low', 'volume', 'pct_chg', 'change', 'turnover_rate']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
    df['ma5'] = df['close'].rolling(5).mean()
    df['ma20'] = df['close'].rolling(20).mean()
    ret = df['close'].pct_change().fillna(0)
    up = ret.clip(lower=0)
    down = (-ret).clip(lower=0)
    rs = up.rolling(14).mean() / down.rolling(14).mean().replace(0, np.nan)
    df['rsi14'] = 100 - (100 / (1 + rs))
    df.loc[rs.isna(), 'rsi14'] = np.nan
    df['date'] = df['date'].dt.strftime('%Y-%m-%d')
    return df


def fetch_company_profile():
    try:
        df = ak.stock_profile_cninfo(symbol=SYMBOL)
        if df.empty:
            return {}
        row = df.iloc[0]
        return {
            'company_name': safe_text(row.get('公司名称')),
            'english_name': safe_text(row.get('英文名称')),
            'industry': safe_text(row.get('所属行业')),
            'market': safe_text(row.get('所属市场')),
            'established': safe_text(row.get('成立日期')),
            'listed_date': safe_text(row.get('上市日期')),
            'website': safe_text(row.get('官方网站')),
            'legal_representative': safe_text(row.get('法人代表')),
            'main_business': safe_text(row.get('主营业务')),
            'introduction': safe_text(row.get('机构简介')),
        }
    except Exception:
        return {}


def fetch_financials():
    try:
        indicator_df = ak.stock_financial_analysis_indicator_em(symbol=SYMBOL_EM, indicator='按报告期')
    except Exception:
        indicator_df = pd.DataFrame()

    items = []
    if not indicator_df.empty:
        for _, row in indicator_df.head(6).iterrows():
            report_date = row.get('REPORT_DATE_NAME') or row.get('REPORT_DATE')
            eps = row.get('EPSJB')
            if pd.isna(eps):
                eps = row.get('EPSXS')
            roe = row.get('ROEJQ')
            net_profit = row.get('PARENTNETPROFIT')
            revenue = row.get('TOTALOPERATEREVE')
            liability = row.get('LIABILITY')
            items.append({
                'period': safe_text(report_date),
                'report_date': safe_text(report_date),
                'eps': safe_text(eps),
                'roe': safe_text(roe),
                'net_profit': safe_text(net_profit),
                'revenue': safe_text(revenue),
                'liability': safe_text(liability),
            })

    return items[:4]


def classify_news(title, content):
    text = f"{title or ''} {content or ''}".lower()
    if any(k in text for k in ['研发', '创新', '临床', '药物', '疗法', '技术', '试验', '授权', '合作', '平台']):
        return '技术创新'
    if any(k in text for k in ['管理', '人事', '董事', '高管', '内部', '财务', '融资', '战略', '收购', '并购', '调整', '补缴', '税款', '公告']):
        return '公司内部'
    return '行业动态'


def fetch_news():
    try:
        df = ak.stock_news_em(symbol=SYMBOL)
        if df.empty:
            return []
        cutoff = datetime.now() - pd.Timedelta(days=180)
        out = []
        for _, row in df.iterrows():
            date_raw = row.get('发布时间') or row.get('日期') or row.get('时间')
            date_value = pd.to_datetime(date_raw, errors='coerce')
            if pd.notna(date_value) and pd.Timestamp(date_value) < cutoff:
                continue
            title = safe_text(row.get('标题') or row.get('新闻标题'))
            content = safe_text(row.get('新闻内容') or row.get('内容'))
            source = safe_text(row.get('文章来源') or row.get('来源'))
            has_data = bool(re.search(r'\d', content))
            category = classify_news(title, content)
            data_note = None
            if has_data:
                data_note = f"含数据信息 · 数据来源：{source or '公开披露'}"
            out.append({
                'title': title,
                'date': safe_text(date_raw),
                'url': safe_text(row.get('链接') or row.get('新闻链接')),
                'source': source,
                'content': content,
                'category': category,
                'has_data': has_data,
                'data_note': data_note,
            })
            if len(out) >= 20:
                break
        return out
    except Exception:
        return []


def build_payload():
    df = fetch_daily()
    profile = fetch_company_profile()
    financials = fetch_financials()
    news = fetch_news()

    latest = df.iloc[-1]
    start = df.iloc[0]
    close = df['close'].astype(float)
    ret = close.pct_change().dropna()
    drawdown = 1 - close / close.cummax()
    latest_close = float(latest['close'])
    start_close = float(start['close'])
    total_return = (latest_close / start_close - 1) * 100 if start_close else 0
    max_drawdown = drawdown.max() * 100 if not drawdown.empty else 0
    volatility = ret.std() * (252 ** 0.5) * 100 if not ret.empty else 0
    latest_ma5 = float(latest['ma5']) if pd.notna(latest['ma5']) else latest_close
    latest_ma20 = float(latest['ma20']) if pd.notna(latest['ma20']) else latest_close
    latest_rsi = float(latest['rsi14']) if pd.notna(latest['rsi14']) else np.nan

    if pd.notna(latest_rsi):
        if latest_close > latest_ma20 and latest_rsi > 60:
            posture = '偏强势，短期动能较好'
            strategy = '短线可关注回调买点，若站稳均线系统则继续持有。'
            risk_hint = '若价格回落至均线下方，需警惕短期回调风险。'
        elif latest_close < latest_ma20 and latest_rsi < 40:
            posture = '偏弱势，短线风险偏高'
            strategy = '以观察和轻仓为主，等待量能和均线系统同时改善。'
            risk_hint = '均线空头排列下，回撤风险和止损要求都更高。'
        else:
            posture = '震荡格局，需关注分水岭'
            strategy = '可采用区间操作，重点观察突破与回踩确认。'
            risk_hint = '价格在关键位附近震荡，盲目追高容易被套。'
    else:
        posture = '震荡格局，需关注分水岭'
        strategy = '以区间操作和仓位控制为主。'
        risk_hint = '短期数据不足时，宜提高止损意识。'

    if total_return > 0 and max_drawdown < 25:
        risk_level = '中低风险'
        analysis = '整体趋势向好，适合逢低关注，但仍需保持节奏，避免追高。'
    elif total_return > 0 and max_drawdown >= 25:
        risk_level = '中高风险'
        analysis = '股价虽然有反弹，但回撤较深，建议控制仓位，等待回踩确认。'
    else:
        risk_level = '高风险'
        analysis = '当前走势偏弱，建议以观望为主，等待基本面或技术面同时改善。'

    payload = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'symbol': SYMBOL,
        'company': profile,
        'latest_date': latest['date'],
        'date_range': [df['date'].iloc[0], df['date'].iloc[-1]],
        'summary': {
            'start_close': round(float(start_close), 2),
            'latest_close': round(latest_close, 2),
            'total_return_pct': round(float(total_return), 2),
            'max_drawdown_pct': round(float(max_drawdown), 2),
            'volatility_pct': round(float(volatility), 2),
            'latest_ma5': round(float(latest_ma5), 2),
            'latest_ma20': round(float(latest_ma20), 2),
            'latest_rsi14': round(float(latest_rsi), 2) if pd.notna(latest_rsi) else None,
            'latest_change_pct': round(float(latest['pct_chg']), 2) if pd.notna(latest['pct_chg']) else None,
            'risk_level': risk_level,
            'posture': posture,
            'analysis': analysis,
            'risk_hint': risk_hint,
            'strategy': strategy,
        },
        'history': [
            {
                'date': row['date'],
                'open': round(float(row['open']), 2) if pd.notna(row['open']) else None,
                'high': round(float(row['high']), 2) if pd.notna(row['high']) else None,
                'low': round(float(row['low']), 2) if pd.notna(row['low']) else None,
                'close': round(float(row['close']), 2) if pd.notna(row['close']) else None,
                'volume': int(row['volume']) if pd.notna(row['volume']) else None,
                'change_pct': round(float(row['pct_chg']), 2) if pd.notna(row['pct_chg']) else None,
                'ma5': round(float(row['ma5']), 2) if pd.notna(row['ma5']) else None,
                'ma20': round(float(row['ma20']), 2) if pd.notna(row['ma20']) else None,
                'rsi14': round(float(row['rsi14']), 2) if pd.notna(row['rsi14']) else None,
            }
            for _, row in df.iterrows()
        ],
        'financials': financials,
        'news': news,
    }
    return payload


def main():
    payload = build_payload()
    with open(OUTPUT_DIR / 'dashboard_data.json', 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print('Wrote', OUTPUT_DIR / 'dashboard_data.json')


if __name__ == '__main__':
    main()
