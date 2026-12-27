"""Publish only a generated dashboard and JSON, never contributor HTML."""
import base64
import datetime as dt
import json
import re
import shutil
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path
from acceptance import SVG
from ppm import check_html, samples

REPO = 'https://github.com/klarkxy/pelicans-per-month'


def table(rows):
    if not rows:
        return ''
    content = []
    maximum = max(1, max(r['ppm'] for r in rows))
    for r in sorted(rows,key=lambda x:-x['ppm']):
        model,client,effort = map(escape,r['group'])
        name = escape((r.get('plan_name') or '').strip() or r['plan'])
        content.append(f"""<tr><td><strong>{name}</strong>
        <small>{model} · {client} · {effort}</small></td>
        <td>${r['usd']:,.2f}</td><td><b>{r['ppm']:,}</b>
        <meter min="0" max="{maximum}" value="{r['ppm']}"></meter></td>
        <td>{r['per_usd']:,.2f}</td><td>{r['pph']:,.1f}</td>
        <td>{r['n']} / {r['authors']}</td><td>{escape(r['confidence'])}</td></tr>""")
    return """<div class="scroll"><table><thead><tr><th>套餐与配置</th><th>月费</th>
    <th>只 / 月 ↓</th><th>只 / 美元</th><th>只 / 小时</th><th>样本 / 作者</th>
    <th>置信度</th></tr></thead><tbody>""" + ''.join(content) + '</tbody></table></div>'


def preview_svg(raw):
    """Rebuild an SVG image from checked XML. Never serve HTML or user-controlled URLs."""
    svg = check_html(raw)
    for n in svg.iter():
        n.tag = n.tag.removeprefix(SVG)
        n.tail = None
        n.text = None
    svg.set('xmlns',SVG[1:-1])
    return ET.tostring(svg,encoding='utf-8')


def preview(raw):
    return 'data:image/svg+xml;base64,'+base64.b64encode(preview_svg(raw)).decode('ascii')


def card(s,report,preview_dir=None):
    sample = s['sample']
    path = Path('submissions')/sample/'pelican.html'
    image = ''
    if path.exists():
        if preview_dir is not None:
            preview_dir = Path(preview_dir)
            preview_dir.mkdir(parents=True, exist_ok=True)
            (preview_dir/f'{sample}.svg').write_bytes(preview_svg(path.read_bytes()))
            image = f'<img loading="lazy" alt="作品预览" src="previews/{escape(sample)}.svg">'
        else:
            image = f'<img loading="lazy" alt="作品预览" src="{preview(path.read_bytes())}">'
    group = tuple(s[k] for k in ('model','harness','effort'))
    reasons = list(s.get('reasons',[]))
    if s.get('setup') != 'clean' and '非纯净环境' not in reasons:
        reasons.append('非纯净环境')
    group_ranked = [r for r in report['ranked'] if tuple(r['group'])==group]
    group_estimates = [r for r in report['estimates'] if tuple(r['group'])==group]
    participating = lambda rows: any('samples' not in r or sample in r['samples'] for r in rows)
    if reasons:
        status = '仅展出 · '+'、'.join(reasons)
    elif participating(group_ranked):
        status = '已参与排名'
    elif any(sample in r['samples'] for r in report.get('projections', [])):
        status = '仅展出 · 暂无同客户端套餐换算'
    elif participating(group_estimates):
        status = '仅展出 · 置信度低'
    elif (group_ranked or group_estimates) and s['usage'].get('cache_write'):
        status = '仅展出 · 缓存写暂缺费率'
    elif any(tuple(r['group'])==group for r in report.get('skipped',[])):
        status = '仅展出 · 暂无可用换算'
    else:
        status = '仅展出 · 样本或置信度不足'
    checks = s.get('checks',{})
    summary = f"{sum(v is None for v in checks.values())}/{len(checks)} 项通过"
    detail = ''.join(f'<li>{escape(k)} · {escape(v or "通过")}</li>' for k,v in checks.items())
    usage = ' · '.join(
        f"{name} {f'{val:,}' if (val := s['usage'][k]) is not None else '—'}"
        for k,name in zip(('input','cache_read','cache_write','output'),('输入','缓存读','缓存写','输出'))
    )
    duration = f"{s['duration_ms']/1000:.2f} 秒" if s['duration_ms'] is not None else '耗时未知'
    meta = [escape(s['harness']), escape(s['effort']),
            '纯净环境' if s.get('setup') == 'clean' else '非纯净环境',
            f"@{escape(s['author'])}"]
    return f"""<article class="entry">{image}<strong>{escape(s['model'])}</strong>
      <small>{' · '.join(meta)}</small>
      <p>{escape(status)}</p><small>{usage}<br>{duration}</small>
      <details><summary>{summary}</summary><ul>{detail}</ul></details>
      <a href="{REPO}/blob/main/submissions/{escape(sample)}/pelican.html">作品源码 ↗</a></article>"""


def render(report, entries, upstream, preview_dir=None):
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime('%Y.%m.%d')
    cards = []
    for s in sorted(entries,key=lambda x:x['sample'].split('_')[1],reverse=True):
        cards.append(card(s,report,preview_dir=preview_dir))
    ranked = table(report['ranked']) or """<div class="empty"><strong>等待首组达标样本</strong>
    <p>同一模型、客户端和思考档只需 1 份纯净环境、14 项全过且计量完整的样本，且同客户端套餐有换算依据即可上榜；当前样本/作者数与置信度档位会如实标出。</p></div>"""
    estimates = table(report['estimates'])
    template = Path('site.html').read_text(encoding='utf8')
    tokens = {
        '@REPO@': REPO,
        '@DATE@': today,
        '@COUNT@': str(len(entries)),
        '@AUTHORS@': str(len({s['author'] for s in entries})),
        '@PLANS@': str(len(report['ranked'])),
        '@UPSTREAM@': escape(upstream),
        '@RANK@': ranked,
        '@LOW@': '<h2>低置信度估算</h2>'+estimates if estimates else '',
        '@ENTRIES@': ''.join(cards) or '<p>还没有投稿。第一只会是谁画的？</p>',
    }
    pattern = re.compile('|'.join(re.escape(k) for k in tokens))
    return pattern.sub(lambda m: tokens[m.group(0)], template)


if __name__ == '__main__':
    out = Path('_site')
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    html = render(json.loads(Path('report.json').read_text(encoding='utf8')),list(samples(Path('submissions'))),
                  Path('upstream.txt').read_text(encoding='utf8').strip(),preview_dir=out/'previews')
    (out/'index.html').write_text(html,encoding='utf8')
    shutil.copyfile('report.json',out/'report.json')
