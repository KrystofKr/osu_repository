"""Uložení výsledků a sazba zprávy z jediné textové šablony."""

from html import escape
from importlib.metadata import version
from pathlib import Path
import re

from jinja2 import Environment, FileSystemLoader, StrictUndefined
import pandas as pd
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from .plots import condition_text, save_figures
from .prepare import DATA_ATTRIBUTES, SCHEMAS, write_raw_database
from .source import write_json


BAND_NAMES = (
    'delivery_band', 'delay_band', 'goods_value_band', 'freight_ratio_band',
    'item_count_band', 'seller_count_band', 'installments_band',
    'cross_state_band', 'main_category_group',
)
SAMPLE_COLUMNS = (
    'order_id', 'customer_state', 'item_count', 'seller_count',
    'goods_value_cents', 'delivery_days', 'review_score',
)


def number(value):
    return 'nedostupné' if value is None else f'{value:,}'.replace(',', ' ')


def decimal(value):
    return 'nedostupné' if value is None else f'{value:.2f}'.replace('.', ',')


def percent(value):
    return 'nedostupné' if value is None else decimal(100 * value) + ' %'


def yes_no(value):
    if value is None:
        return 'nedostupné'
    return 'ano' if value else 'ne'


def describe(condition):
    labels = {
        ('delay_band', 'late_8_plus'): 'zpoždění alespoň 8 dní',
        ('delay_band', 'late_4_7'): 'zpoždění 4–7 dní',
        ('item_count_band', '2'): 'dvě položky',
        ('cross_state_band', 'none'): 'všechny položky od prodejců ze stejného státu jako zákazník',
    }
    descriptions = []
    for name, value in sorted(condition.items()):
        if name == 'customer_state':
            description = 'stát zákazníka ' + str(value)
        else:
            description = labels.get((name, str(value)), f'{name}={value}')
        descriptions.append(description)
    return ' a '.join(descriptions)


def report_context(results):
    context = dict(results)
    context['ft_example'] = next(iter(results['presentation']['ft']), None)
    context['cf_example'] = next(iter(results['presentation']['cf']), None)
    context['attribute_count'] = len(DATA_ATTRIBUTES)
    context['band_names'] = BAND_NAMES
    context['sample_columns'] = SAMPLE_COLUMNS
    context['financial'] = results['quality']['financial_reconciliation']
    context['duplicate_count'] = sum(
        source['exact_duplicates'] for source in results['quality']['sources'].values()
    )
    rows = results['diagnostics']['selection']['periods']['all']['rows']
    context['late'] = next(row for row in rows if row['delay_band'] == 'late_8_plus')
    context['cf_failed_thresholds'] = []
    example = context['cf_example']
    if example and example['control']['status'] == 'available':
        context['cf_failed_thresholds'] = [
            name for name, passed in example['control']['thresholds_passed'].items()
            if not passed
        ]
    packages = ('cleverminer', 'pandas', 'numpy', 'reportlab', 'pypdf')
    context['versions'] = ', '.join(name + ' ' + version(name) for name in packages)
    context['cleverminer_version'] = version('cleverminer')
    return context


def render_report(root: Path, results: dict) -> str:
    environment = Environment(
        loader=FileSystemLoader(root / 'report'),
        undefined=StrictUndefined,
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    environment.filters.update(
        number=number, decimal=decimal, percent=percent, yes_no=yes_no,
        condition=condition_text, describe=describe,
    )
    template = environment.get_template('template.md')
    return template.render(**report_context(results))


def write_markdown(root: Path, results: dict) -> Path:
    destination = root / 'report/report.md'
    destination.write_text(render_report(root, results), encoding='utf-8')
    return destination


class ReportDocument(SimpleDocTemplate):
    def afterFlowable(self, flowable):
        if hasattr(flowable, 'outline_key'):
            self.canv.bookmarkPage(flowable.outline_key)
            self.canv.addOutlineEntry(
                flowable.getPlainText(), flowable.outline_key,
                level=flowable.outline_level,
            )


def render_pdf(root, destination, markdown):
    assets = root / 'report/assets'
    pdfmetrics.registerFont(TTFont('OlistSans', str(assets / 'DejaVuSans.ttf')))
    pdfmetrics.registerFont(TTFont('OlistSansBold', str(assets / 'DejaVuSans-Bold.ttf')))
    blue = colors.HexColor('#234d65')
    body = ParagraphStyle(
        'body', fontName='OlistSans', fontSize=10, leading=14.5, spaceAfter=9,
    )
    heading = ParagraphStyle(
        'heading', parent=body, fontName='OlistSansBold', fontSize=16,
        leading=21, textColor=blue, spaceAfter=12, keepWithNext=True,
    )
    subheading = ParagraphStyle(
        'subheading', parent=body, fontName='OlistSansBold', fontSize=11.5,
        leading=16, textColor=blue, spaceBefore=6, spaceAfter=6, keepWithNext=True,
    )
    small = ParagraphStyle('small', parent=body, fontSize=8.4, leading=11, spaceAfter=0)
    header = ParagraphStyle('header', parent=small, fontName='OlistSansBold', textColor=blue)
    caption = ParagraphStyle(
        'caption', parent=body, fontSize=8.2, leading=11,
        textColor=colors.HexColor('#4e606b'),
    )
    callout = ParagraphStyle(
        'callout', parent=body, backColor=colors.HexColor('#edf3f6'),
        borderPadding=8, spaceBefore=6, spaceAfter=14,
    )
    code = ParagraphStyle(
        'code', parent=body, fontSize=8.3, leading=12,
        backColor=colors.HexColor('#edf3f6'), borderPadding=8, spaceAfter=15,
    )
    bullet = ParagraphStyle('bullet', parent=body, leftIndent=12, bulletIndent=0, spaceAfter=5)
    lines = markdown.splitlines()
    story = []
    i = 0
    widths = None
    image_height = 190
    page_start = True

    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line:
            continue
        if line == '<!-- page -->':
            story.append(PageBreak())
            page_start = True
        elif line.startswith('<!-- widths:'):
            values = line.removeprefix('<!-- widths:').removesuffix(' -->')
            widths = [float(value) for value in values.split(',')]
        elif line.startswith('<!-- image-height:'):
            image_height = float(line.removeprefix('<!-- image-height:').removesuffix(' -->'))
        elif line.startswith('#'):
            style = heading if page_start or line.startswith('## ') else subheading
            title = Paragraph(escape(line.lstrip('# ')), style)
            if page_start:
                title.outline_key = f'page-{len(story)}'
                title.outline_level = 0 if line.startswith('## ') else 1
                page_start = False
            story.append(title)
        elif line.startswith('|'):
            rows = [line]
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(lines[i].strip())
                i += 1
            rows = [row for row in rows if not re.fullmatch(r'[| :\-]+', row)]
            data = []
            for row_index, row in enumerate(rows):
                style = header if row_index == 0 else small
                cells = row.strip('|').split('|')
                data.append([
                    Paragraph(escape(cell.strip().replace('\\|', '|')), style)
                    for cell in cells
                ])
            grid = Table(
                data, colWidths=widths or [511 / len(data[0])] * len(data[0]),
                repeatRows=1, hAlign='LEFT',
            )
            grid.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#dce9f0')),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f6f8fa')]),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('GRID', (0, 0), (-1, -1), .25, colors.HexColor('#ced9df')),
                ('LEFTPADDING', (0, 0), (-1, -1), 5),
                ('RIGHTPADDING', (0, 0), (-1, -1), 5),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ]))
            story.extend([grid, Spacer(1, 10)])
            widths = None
        elif line.startswith('!['):
            match = re.fullmatch(r'!\[(.*?)\]\((.*?)\)', line)
            image = Image(str((root / 'report' / match[2]).resolve()))
            factor = min(511 / image.imageWidth, image_height / image.imageHeight)
            image.drawWidth = image.imageWidth * factor
            image.drawHeight = image.imageHeight * factor
            story.extend([image, Spacer(1, 5), Paragraph(escape(match[1]), caption)])
        elif line.startswith('```'):
            chunk = []
            while i < len(lines) and not lines[i].startswith('```'):
                chunk.append(lines[i])
                i += 1
            i += 1
            story.append(Paragraph('<br/>'.join(escape(value) for value in chunk), code))
        elif link := re.fullmatch(r'\[([^\]]+)\]\((https?://[^)]+)\)', line):
            label, url = link.groups()
            markup = f'<link href="{escape(url)}" color="#234d65"><u>{escape(label)}</u></link>'
            story.append(Paragraph(markup, body))
        else:
            if line.startswith('> '):
                style = callout
            elif line.startswith('- '):
                style = bullet
            else:
                style = body
            text = line[2:] if line.startswith(('> ', '- ')) else line
            story.append(Paragraph(
                escape(text), style, bulletText='•' if line.startswith('- ') else None,
            ))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont('OlistSans', 7)
        canvas.setFillColor(blue)
        canvas.drawRightString(A4[0] - 42, 23, str(document.page))
        canvas.restoreState()

    document = ReportDocument(
        str(destination), pagesize=A4, leftMargin=36, rightMargin=36,
        topMargin=36, bottomMargin=36, title='Olist — dobývání znalostí',
        lang='cs-CZ', invariant=1,
    )
    document.build(story, onFirstPage=footer, onLaterPages=footer)


def write_report(root: Path, results: dict, *, markdown=False) -> int:
    text = render_report(root, results)
    destination = root / 'report/Olist_GUHA_zprava.pdf'
    render_pdf(root, destination, text)
    reader = PdfReader(destination)
    a4 = all(
        abs(float(page.mediabox.width) - A4[0]) <= .5
        and abs(float(page.mediabox.height) - A4[1]) <= .5
        for page in reader.pages
    )
    if not 5 <= len(reader.pages) <= 15 or not a4:
        raise ValueError('Zpráva musí mít 5–15 stran A4.')
    compact = ''.join(''.join(page.extract_text() for page in reader.pages).split())
    expected = [
        *[f'{table}.{column}' for table, columns in SCHEMAS.items() for column in columns],
        *DATA_ATTRIBUTES,
    ]
    if any(name not in compact for name in expected):
        raise ValueError('Ve zprávě chybí zdrojové pole nebo analytický atribut.')
    markdown_path = root / 'report/report.md'
    if markdown:
        markdown_path.write_text(text, encoding='utf-8')
    else:
        markdown_path.unlink(missing_ok=True)
    return len(reader.pages)


def _rule_table(rules, columns, control_columns):
    records = []
    for rule in rules:
        record = {'condition': condition_text(rule['condition'])}
        for column in columns:
            record[column] = rule[column]
        for output, column in control_columns.items():
            record[output] = rule['control'].get(column)
        records.append(record)
    return pd.DataFrame(records, columns=['condition', *columns, *control_columns])


def save_outputs(root, raw, features, *, quality, config, ft, cf, diagnostics, presentation, run_id):
    """Uloží připravená data, obě úlohy a zprávu ze stejných vypočtených výsledků."""
    orders = features.categorized
    reviews = features.populations['P_review']
    discovery_review = orders.review_eligible & orders.cohort.eq('discovery')
    sample = features.analytical.loc[discovery_review, list(SAMPLE_COLUMNS)].head(1)
    results = {
        'status': 'complete', 'run_id': run_id, 'config': config,
        'source': raw.audit['source_metadata'], 'quality': quality,
        'categories': features.categories, 'diagnostics': diagnostics,
        'ft': ft, 'cf': cf, 'presentation': presentation,
        'sample': sample.to_dict('records')[0] if len(sample) else {},
        'purchase_period': [
            str(value)[:10] for value in (
                orders.order_purchase_timestamp.min(), orders.order_purchase_timestamp.max(),
            )
        ],
        'review_profiles': {
            cohort: {
                'n': int(reviews.cohort.eq(cohort).sum()),
                'low_n': int((reviews.cohort.eq(cohort) & reviews.low_rating.eq('ano')).sum()),
            }
            for cohort in ('discovery', 'control')
        },
    }
    write_raw_database(
        raw, root / 'data/olist.sqlite', analytical=features.analytical, categorized=orders,
    )
    orders.to_csv(
        root / 'data/orders.csv', index=False,
        date_format='%Y-%m-%d %H:%M:%S', float_format='%.17g',
    )
    save_figures(root, presentation)
    ft_table = _rule_table(
        ft['rules'], ['base', 'segment_n', 'confidence', 'lift'],
        {'control_n': 'segment_n', 'control_confidence': 'confidence', 'control_pass': 'stable_thresholds'},
    )
    cf_table = _rule_table(
        cf['rules'],
        ['segment_n', 'dominant_band', 'dominant_share', 'reference_share', 'difference_pp', 'selected'],
        {'control_n': 'segment_n', 'control_share': 'dominant_share', 'control_pass': 'stable_thresholds'},
    )
    outputs = root / 'outputs'
    outputs.mkdir(exist_ok=True)
    ft_table.to_csv(outputs / 'ft.csv', index=False, float_format='%.17g')
    cf_table.to_csv(outputs / 'cf.csv', index=False, float_format='%.17g')
    pages = write_report(root, results)
    write_json(outputs / 'results.json', results)
    return pages
