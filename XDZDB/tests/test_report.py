from pathlib import Path
from copy import deepcopy
import shutil

from jinja2 import UndefinedError
import pandas as pd
from pypdf import PdfReader
import pytest

from olist.categories import prepare_features
from olist import report
from olist.mining import evaluate_control, fourfold_metrics, histogram_metrics
from olist.plots import build_presentation, review_filter_diagnostics
from olist.prepare import build_analytical, validate_tables
from olist.report import render_report, save_outputs, write_markdown, write_report
from olist.source import read_json


@pytest.fixture
def report_inputs(tmp_path, analytical_tables):
    root = tmp_path
    project = Path(__file__).resolve().parents[1]
    shutil.copytree(project / 'report/assets', root / 'report/assets')
    shutil.copy2(project / 'report/template.md', root / 'report/template.md')
    raw = validate_tables(analytical_tables)
    raw.audit['source_metadata'] = {'dataset': 'Test Olist', 'license': 'test'}
    analytical = build_analytical(raw)
    features = prepare_features(analytical.orders)
    quality = {**analytical.audit, **features.audit}
    config = {
        'split_fraction': .8, 'epsilon': 1e-12,
        'ft': {
            'attributes': ['item_count_band'], 'max_length': 1,
            'quantifiers': {'Base': 1, 'conf': .5, 'aad': 0},
            'target': {'name': 'low_rating', 'value': 'ano'},
        },
        'cf': {
            'attributes': ['customer_state'], 'max_length': 1,
            'quantifiers': {'Base': 1, 'RelMax': .7}, 'min_difference': 0,
            'target': 'delivery_band', 'target_order': ['0-7', '8-14', '15-21', '22+'],
        },
    }
    reviews = features.populations['P_review']
    delivery = features.populations['P_delivery']
    ft_condition = {'item_count_band': '2'}
    cf_condition = {'customer_state': 'SP'}
    ft_rule = {
        'rule_id': 1, 'text': 'two items', 'condition': ft_condition,
        'conclusion': {'low_rating': 'ano'},
        **fourfold_metrics(reviews, ft_condition, 'low_rating', 'ano'),
    }
    cf_rule = {
        'rule_id': 1, 'text': 'state SP', 'condition': cf_condition,
        **histogram_metrics(delivery, cf_condition, 'delivery_band', config['cf']['target_order'], 0, 1e-12),
    }
    ft = {
        'rule_count': 1, 'population_n': 1, 'positive_n': 1,
        'reference': 1.0, 'rules': [ft_rule],
    }
    cf = {
        'rule_count': 1, 'population_n': 1, 'selected_count': 1,
        'target_order': config['cf']['target_order'], 'rules': [cf_rule],
    }
    return root, raw, features, quality, config, ft, cf


@pytest.mark.parametrize('findings', [True, False])
def test_save_outputs_and_optional_report_use_the_same_results(report_inputs, findings, monkeypatch):
    root, raw, features, quality, config, ft, cf = report_inputs
    if not findings:
        config['ft']['quantifiers']['Base'] = config['cf']['quantifiers']['Base'] = 2
        ft.update(rule_count=0, rules=[])
        cf.update(rule_count=0, selected_count=0, rules=[])
    for kind, result, population in (
        ('ft', ft, features.populations['P_review']),
        ('cf', cf, features.populations['P_delivery']),
    ):
        evaluated = evaluate_control(
            result, population.iloc[:0], config[kind], 1e-12, kind=kind,
        )
        result.update(evaluated)
    presentation = build_presentation(features.categorized, features.categories, quality, ft, cf)
    diagnostics = review_filter_diagnostics(
        features.categorized, features.categories['categories']['delay_band'],
    )
    markdown = root / 'report/report.md'
    markdown.write_text('Outdated generated text')
    in_memory = {}

    def capture_report(root, results):
        in_memory.update(deepcopy(results))
        return write_report(root, results)

    monkeypatch.setattr(report, 'write_report', capture_report)
    pages = save_outputs(
        root, raw, features, quality=quality, config=config, ft=ft, cf=cf,
        diagnostics=diagnostics, presentation=presentation, run_id='report-test',
    )
    assert pages == 14
    assert not markdown.exists()
    saved = read_json(root / 'outputs/results.json')
    assert render_report(root, saved) == render_report(root, in_memory)
    assert saved['ft'] == ft and saved['cf'] == cf
    assert saved['quality']['financial_reconciliation']['price_cents']['difference'] == 0
    assert len(pd.read_csv(root / 'data/orders.csv')) == 2
    ft_csv = pd.read_csv(root / 'outputs/ft.csv', keep_default_na=False)
    cf_csv = pd.read_csv(root / 'outputs/cf.csv', keep_default_na=False)
    assert ft_csv.columns.tolist() == [
        'condition', 'base', 'segment_n', 'confidence', 'lift',
        'control_n', 'control_confidence', 'control_pass',
    ]
    assert cf_csv.columns.tolist() == [
        'condition', 'segment_n', 'dominant_band', 'dominant_share',
        'reference_share', 'difference_pp', 'selected',
        'control_n', 'control_share', 'control_pass',
    ]
    assert len(ft_csv) == len(cf_csv) == int(findings)
    if findings:
        assert ft_csv.iloc[0]['base'] == 1 and ft_csv.iloc[0]['confidence'] == 1
        assert cf_csv.iloc[0]['segment_n'] == 1 and cf_csv.iloc[0]['dominant_share'] == 1
        assert ft_csv.iloc[0]['control_pass'] == cf_csv.iloc[0]['control_pass'] == ''
    text = '\n'.join(page.extract_text() for page in PdfReader(root / 'report/Olist_GUHA_zprava.pdf').pages)
    assert 'None' not in text and 'nan%' not in text.lower()
    assert 'nedostupné' in text
    if not findings:
        assert 'Žádné pravidlo nesplnilo' in text and 'Žádná CF skupina nesplnila' in text
    assert write_markdown(root, saved) == markdown
    assert markdown.read_text() == render_report(root, saved)
    template = root / 'report/template.md'
    template.write_text(template.read_text() + '\nVěta doplněná přímo do šablony.\n')
    assert write_report(root, saved, markdown=True) == 14
    assert 'Věta doplněná přímo do šablony.' in markdown.read_text()
    text = '\n'.join(page.extract_text() for page in PdfReader(root / 'report/Olist_GUHA_zprava.pdf').pages)
    assert 'Věta doplněná přímo do šablony.' in text


def test_unknown_template_value_stops_rendering_instead_of_hiding_it(report_inputs):
    root, raw, features, quality, config, ft, cf = report_inputs
    (root / 'report/template.md').write_text('Výsledek: {{ neexistujici_hodnota }}')
    context = {
        'presentation': {'ft': [], 'cf': []}, 'quality': quality,
        'diagnostics': review_filter_diagnostics(
            features.categorized, features.categories['categories']['delay_band'],
        ),
    }
    with pytest.raises(UndefinedError, match='neexistujici_hodnota'):
        render_report(root, context)
    assert not (root / 'report/report.md').exists()
