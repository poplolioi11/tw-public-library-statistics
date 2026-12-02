#!/usr/bin/env python3
"""Reproduce the library block of Taichung's September 2026 statistical bulletin."""
import argparse
from collections import Counter
import csv
from decimal import Decimal, ROUND_HALF_UP
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import sys

import pdfplumber
import pypdfium2
from pypdf import PdfReader

BATCH = 'taichung_library_202609'
SOURCE_ID = 'taichung-library-202609'
RAW = Path('raw') / SOURCE_ID
SOURCE_FILE = RAW / 'monthly-202609.pdf'
HASH = '241b9291319d150f2c8b36efb83c321f3891b468ca9583cbb25d43479e238ff2'
SIZE = 36114177
URL = 'https://www.dbas.taichung.gov.tw/media/1490440/11509%E7%B5%B1%E8%A8%88%E6%9C%88%E5%A0%B1.pdf'
PAGE, PRINTED_PAGE = 42, '39'
PAGE_URL = f'{URL}#page={PAGE}'
CATALOGUE = 'https://www.dbas.taichung.gov.tw/3413223/post'
LICENSE_EVIDENCE = 'https://www.dbas.taichung.gov.tw/565967/post'
LICENSE = 'https://data.gov.tw/license'
COLLECTION_NOTE = '②係指期底數，自111年起包含電子書。'
VISITS_NOTE = '①資料自107年起開始統計。'
SOURCE_NOTE = '資料來源：臺中市政府文化局、臺中市政府運動局、臺中市立圖書館、臺中市文化資產處'
SCOPE = '臺中市統計月報表42「圖書館概況」所列臺中市統計；原表未逐館分列。'
METHOD = 'pdfplumber座標、PDFium格域及pypdf版面逐格比對；只以原頁圖像核讀非文字層表題、欄頭、期別及註腳'
BOUNDS = (90, 147, 198.5, 249.8, 305)
TABLE_TITLE = '藝文體育／圖書館概況'
METRICS = (
    ('visits', '參訪人次', '參訪人次①', '人次'),
    ('loan-visits', '借閱人次', '借閱人次', '人次'),
    ('collection', '館藏數量', '館藏數量②', '冊、張、片、捲'),
    ('loan-volumes', '借閱冊數', '借閱冊數', '冊'),
)
MONTHS = tuple((114, m) for m in range(9, 13)) + tuple((115, m) for m in range(1, 10))
PERIODS = (
    tuple((f'{year}年', year, None) for year in range(106, 115))
    + tuple((f'{month}月', year, month) for year, month in MONTHS)
    + (('當期較上期增減', None, None), ('當期較上年同期增減', None, None))
)
COMPARISONS = {
    '當期較上期增減': ('previous-month', '2026-08'),
    '當期較上年同期增減': ('previous-year-month', '2025-09'),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def document():
    return {
        'candidate_id': SOURCE_ID,
        'title': '臺中市統計月報115年9月號表42藝文體育／圖書館概況',
        'publisher': '臺中市政府主計處',
        'official_url': URL,
        'catalogue_url': CATALOGUE,
        'detail_url': PAGE_URL,
        'source_local_path': str(SOURCE_FILE),
        'source_version_id': f'{SOURCE_ID}@sha256:{HASH}',
        'sha256': HASH,
        'source_sha256': HASH,
        'source_bytes': SIZE,
        'retrieved_at': '2026-12-03T07:22:00.368199+08:00',
        'publication_date': '2026-11-13',
        'edition_raw': '115年9月號（115年11月出版）',
        'license_status': 'OGDL-1.0_explicit_publisher_site_notice',
        'license_url': LICENSE,
        'license_evidence_url': LICENSE_EVIDENCE,
        'rights_status': 'publisher_notice_sources_attributed_statistical_projection_only',
        'scope': SCOPE,
        'recheck_interval_days': 365,
    }


def layout_grid(source):
    pdf = PdfReader(source)
    require(len(pdf.pages) == 48, 'Unexpected original PDF page count')
    page = pdf.pages[PAGE - 1]
    rows = []
    for line in page.extract_text(extraction_mode='layout').splitlines():
        fields = line.split()
        if fields and fields[0] == '-2,699,096':
            # pypdf joins adjacent glyphs across the first two cells in this one row.
            # Both independent coordinate readers check the separated original values below.
            require(not rows and len(fields) == 8, 'Unexpected first line join in pypdf')
            fields[:1] = ['-', '2,699,096']
        if len(rows) in (len(PERIODS) - 2, len(PERIODS) - 1) and len(fields) == 1:
            # Some pypdf versions omit all intra-row whitespace in the two change rows.
            # Their nine printed values each have two decimal places.
            if re.fullmatch(r'(?:-?\d+\.\d{2}){9}', fields[0]):
                fields = re.findall(r'-?\d+\.\d{2}', fields[0])
        if len(fields) == 9:
            rows.append(fields[:4])
    require(len(rows) == len(PERIODS), 'pypdf library block row inventory changed')
    return rows


def extract_grid(source):
    """Read the same pinned grid using two positional readers and a layout projection."""
    layout = layout_grid(source)
    scans = []
    with pdfplumber.open(source) as positioned, pypdfium2.PdfDocument(source) as independent:
        require(len(positioned.pages) == len(independent) == 48, 'Original page count differs between readers')
        page = positioned.pages[PAGE - 1]
        require(page.extract_text().splitlines()[-1] == PRINTED_PAGE, 'Original printed page changed')
        words = page.extract_words(x_tolerance=0.2, y_tolerance=1)
        tops = sorted({round(w['top'], 2) for w in words
                       if 495 < w['top'] < 756 and BOUNDS[0] < w['x0'] < w['x1'] < BOUNDS[1]})
        require(len(tops) == len(PERIODS), 'Original statistical data-row inventory differs')
        independent_page = independent[PAGE - 1]
        text = independent_page.get_textpage()
        try:
            for row, top in enumerate(tops, 1):
                values = []
                for slot, (left, right) in enumerate(zip(BOUNDS, BOUNDS[1:])):
                    tokens = sorted(
                        (w for w in words if abs(w['top'] - top) < 0.75 and left <= w['x0'] < w['x1'] <= right),
                        key=lambda w: w['x0'],
                    )
                    require(tokens, f'Expected reviewed glyph or marker in row {row}, column {slot + 2}')
                    raw = ''.join(token['text'] for token in tokens)
                    box = (
                        round(min(token['x0'] for token in tokens), 4),
                        round(min(token['top'] for token in tokens), 4),
                        round(max(token['x1'] for token in tokens), 4),
                        round(max(token['bottom'] for token in tokens), 4),
                    )
                    alternative = re.sub(r'\s+', '', text.get_text_bounded(
                        left=left, right=right, top=page.height-box[1], bottom=page.height-box[3],
                    ))
                    layout_value = layout[row - 1][slot]
                    require(raw == alternative == layout_value,
                            f'Independent readings differ at row {row}, column {slot + 2}: '
                            f'{raw!r} / {alternative!r} / {layout_value!r}')
                    values.append((raw, list(box), alternative, layout_value))
                scans.append(values)
        finally:
            text.close()
            independent_page.close()
    return scans


def classify(label, month, metric):
    if label in COMPARISONS:
        return 'source_reported_period_change', 'comparison_row_with_two_periods', 'source_reported_comparison'
    if metric == 'collection':
        kind = 'stock_month_end' if month else 'stock_year_end'
    else:
        kind = 'flow_source_month' if month else 'flow_source_year'
    status = 'original_month_with_original_year_group' if month else 'original_year_in_row'
    return kind, status, 'published_citywide_period_value'


def read_cells(scans, doc):
    cells = []
    for ordinal, ((label, roc_year, month), row) in enumerate(zip(PERIODS, scans, strict=True), 1):
        comparison = COMPARISONS.get(label)
        display_ordinal = ordinal + (ordinal >= 14)
        for column, (metric_data, evidence) in enumerate(zip(METRICS, row, strict=True), 2):
            metric, indicator, heading, unit_raw = metric_data
            raw, box, pdfium_value, layout_value = evidence
            expected_missing = ordinal == 1 and column == 2
            require((raw == '-') == expected_missing, 'Original missing-marker location differs')
            if raw == '-':
                value = None
                value_status = 'not_available_in_source'
            else:
                require(re.fullmatch(r'-?\d+\.\d{2}' if comparison else r'(?:\d+|\d{1,3}(?:,\d{3})+)', raw),
                        f'Unexpected scalar literal at row {ordinal}, column {column}: {raw!r}')
                value = raw.replace(',', '')
                value_status = 'reported'
            temporal, period_status, role = classify(label, month, metric)
            flags = []
            notes = [SCOPE]
            if metric == 'visits':
                notes.append(VISITS_NOTE)
            if metric == 'collection':
                notes.append(COLLECTION_NOTE)
                flags.append('source_collection_scope_changes_from_2022_ebooks_included')
            if expected_missing:
                flags.append('source_dash_before_start_of_visits_statistics')
            if comparison:
                notes.append('增減列各格採原刊數值，原表未另印比較單位。以115年9月對原標比較期，與數量列分開。')
                flags.append('report_comparison_unit_unstated')
            coords = ','.join(f'{coord:.4f}' for coord in box)
            locator = (f'PDF page {PAGE}, printed page {PRINTED_PAGE}; table 42 / 圖書館概況; '
                       f'data row {ordinal}, displayed row {display_ordinal}, table column {column}; '
                       f'top-left PDF point bbox {coords}')
            cells.append({
                'cell_id': f'{SOURCE_ID}/42/r{ordinal}/c{column}',
                'source_document_id': SOURCE_ID,
                'source_table': '42',
                'source_table_title': TABLE_TITLE,
                'source_row': ordinal,
                'source_column': column,
                'source_table_displayed_row': display_ordinal,
                'source_table_column_block': '圖書館概況',
                'source_pdf_page': PAGE,
                'source_printed_page': PRINTED_PAGE,
                'source_cell_bbox': box,
                'source_locator': locator,
                'source_sha256': HASH,
                'source_version_id': doc['source_version_id'],
                'source_url': PAGE_URL,
                'source_edition': doc['edition_raw'],
                'source_edition_roc': 115,
                'source_heading_unit_raw': unit_raw,
                'source_coverage_note_raw': SOURCE_NOTE,
                'source_year_group_label': f'{roc_year}年' if month else None,
                'source_year_group_basis': ('原表114年年列後接月列' if roc_year == 114 else '原表115年獨立分組列') if month else None,
                'source_period_comparison_current': '2026-09' if comparison else None,
                'source_period_comparison_reference': comparison[1] if comparison else None,
                'row_label_raw': label,
                'column_label_raw': heading,
                'metric_id': f'{metric}-{comparison[0]}' if comparison else metric,
                'metric_raw': f'{indicator}（{label}）' if comparison else indicator,
                'unit': None if comparison else unit_raw,
                'unit_raw': None if comparison else unit_raw,
                'unit_status': 'unconfirmed_comparison_unit' if comparison else 'explicit_original_subcolumn_unit',
                'data_year': roc_year + 1911 if roc_year is not None else None,
                'data_month': month,
                'period_raw': label,
                'period_status': period_status,
                'temporal_kind': temporal,
                'entity_raw': '臺中市',
                'entity_kind': 'county_official_table',
                'geography_vintage': '臺中市，沿用原月報統計口徑',
                'national_libraries_scope': 'not_applicable',
                'population_scope': SCOPE,
                'aggregation_role': role,
                'value': value,
                'value_raw': raw,
                'value_status': value_status,
                'source_notes': notes,
                'quality_flags': flags,
                'independent_check': {'method': METHOD, 'matched': True,
                                      'pdfplumber_raw': raw, 'pdfium_raw': pdfium_value, 'pypdf_layout_raw': layout_value},
            })
    return cells


def verify_grid(scans, cells):
    require(len(cells) == 96 and len({cell['cell_id'] for cell in cells}) == 96,
            'Expected 96 distinct source cells')
    require([cell['value_status'] for cell in cells].count('not_available_in_source') == 1,
            'Expected just one original non-observed position')
    quantities = [[Decimal(raw.replace(',', '')) if raw != '-' else None for raw, *_ in row] for row in scans]
    require(quantities[21] == [1214333, 598269, 7791405, 1671413], 'Original September positions differ')
    for reference_index, recorded in ((20, quantities[22]), (9, quantities[23])):
        computed = [(Decimal(100) * (now / old - 1)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
                    for now, old in zip(quantities[21], quantities[reference_index], strict=True)]
        require(computed == recorded, 'Published comparisons no longer reconcile with the referenced source cells')


def build(root):
    sys.path.insert(0, str(root / 'scripts'))
    import record_io
    from build_discovered_20261028 import adapt
    from build_nov2026_sources import COLUMNS, source_cards, write_json
    from build_nov28_sources import CSV_FIELDS

    original = root / SOURCE_FILE
    with original.open('rb') as stream:
        require(original.stat().st_size == SIZE and hashlib.file_digest(stream, 'sha256').hexdigest() == HASH,
                'Original PDF bytes changed; new edition review required')
    doc = document()
    scans = extract_grid(original)
    cells = read_cells(scans, doc)
    verify_grid(scans, cells)
    rows = []
    for cell in cells:
        row = adapt(cell, doc)
        row.update(source_family='臺中市統計月報表42圖書館概況', publication_year=2026,
                   source_location_kind='verified_original_pdf_cell',
                   license_status=doc['license_status'], license_url=LICENSE,
                   license_scope_inference='臺中市政府主計處網站開放宣告；公開衍生統計事實，原 PDF 由官方提供。',
                   comparability='same_original_table_scope_only; collection_includes_ebooks_from_2022')
        if cell['row_label_raw'] in COMPARISONS:
            row.update(periodicity_raw=None, period_basis='original_two_period_comparison',
                       unit_basis='original_comparison_unit_not_printed')
        require(set(row) <= set(COLUMNS), 'Undeclared canonical fields')
        rows.append({field: row.get(field) for field in COLUMNS})
    require(len({row['observation_id'] for row in rows}) == 96, 'Duplicate canonical identity')
    grid = '\n'.join('\t'.join(raw for raw, *_ in values) for values in scans) + '\n'
    write_json(root / RAW / 'documents.json', {'documents': [doc]})
    write_json(root / RAW / 'definition-evidence.json', source_cards(rows, METHOD))
    record_io.write(root, str(RAW / 'source_cells.jsonl'), cells)
    receipt = {
        'source_id': SOURCE_ID, 'source_url': PAGE_URL, 'source_sha256': HASH,
        'printed_page': PRINTED_PAGE, 'pdf_page': PAGE, 'source_table': '42',
        'source_table_title': TABLE_TITLE, 'records': 96, 'statistical_columns': 4,
        'annual_rows': 9, 'monthly_rows': 13, 'reported_comparison_rows': 2,
        'group_heading_rows_without_statistical_values': ['115年'],
        'matching_original_literals_all_three_readers': len(cells),
        'ordered_numeric_grid_sha256': hashlib.sha256(grid.encode()).hexdigest(),
        'value_statuses': dict(Counter(c['value_status'] for c in cells)),
        'reported_zeroes': sum(c['value'] == '0' for c in cells),
        'original_report_comparisons_verified_against_displayed_quantities': 8,
        'comparison_unit_printed': False,
        'rights_evidence_url': LICENSE_EVIDENCE,
        'source_footnotes_in_scope': [VISITS_NOTE, COLLECTION_NOTE],
        'layout_and_note_review': '原件 PDF 第42頁影像核讀；外框、期別、欄頭與註腳為排版向量，原表數值有文字層。',
        'reader_versions': {name: version(name) for name in ('pdfplumber', 'pypdfium2', 'pypdf')},
        'human_sample_reading_completed': False,
        'human_double_collation_completed': False,
    }
    write_json(root / RAW / 'verification.json', receipt)
    record_io.write(root, f'derived/{BATCH}_observations.jsonl', rows)
    with (root / f'derived/{BATCH}_long.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, 'source_url': row['source_page_url'], 'source_download_url': row['source_url'],
                             'source_local_path': row['source_snapshot_path'], 'source_retrieved_at': row['retrieved_at'],
                             'source_title': doc['title'], 'publication_date': doc['publication_date']})
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--batch', choices=[BATCH], required=True)
    build(parser.parse_args().root.resolve())
