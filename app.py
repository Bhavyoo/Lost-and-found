# ==================== SECTION 1: Imports and app configuration ====================
# Contributor:Bhavya kumar
import os
import csv
import difflib
import re
import tempfile
import uuid
from datetime import date, datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'bhavya_secret_key_lost_and_found'
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024 + 64 * 1024

LOST_CSV = 'lost_items.csv'
FOUND_CSV = 'found_items.csv'
ARCHIVED_FOUND_CSV = 'archived_found_items.csv'
UPLOAD_FOLDER = os.path.join(app.root_path, 'static', 'uploads')
MAX_IMAGE_SIZE = 5 * 1024 * 1024
IMAGE_SIGNATURES = {
    '.jpg': lambda data: data.startswith(b'\xff\xd8\xff'),
    '.jpeg': lambda data: data.startswith(b'\xff\xd8\xff'),
    '.png': lambda data: data.startswith(b'\x89PNG\r\n\x1a\n'),
    '.webp': lambda data: len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WEBP',
}
ITEM_CATEGORIES = [
    ('Electronics', 'Electronics & Gadgets', '▣'),
    ('ID & Documents', 'ID Cards & Documents', '▤'),
    ('Accessories', 'Accessories & Wearables', '⌕'),
    ('Stationery', 'Books & Stationery', '✎'),
    ('Others', 'Other Items', '✦'),
]

CSV_HEADERS = [
    'ItemID', 'ItemName', 'Category', 'Description', 'Location',
    'Date', 'ContactInfo', 'Status', 'Image', 'PostedAt', 'Phone', 'Email',
]


# ==================== SECTION 2: CSV storage and item archiving ====================
# Contributor: Bhavya kumar
def ensure_csv_columns(filename):
    with open(filename, mode='r', newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or CSV_HEADERS[:-1]
        missing_fields = [field for field in CSV_HEADERS if field not in fieldnames]
        if not missing_fields:
            return
        rows = list(reader)

    fieldnames = fieldnames + missing_fields
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w',
            newline='',
            encoding='utf-8',
            dir=os.path.dirname(os.path.abspath(filename)),
            delete=False,
        ) as temporary_file:
            temporary_path = temporary_file.name
            writer = csv.DictWriter(temporary_file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary_path, filename)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.remove(temporary_path)


def write_csv_rows(filename, fieldnames, rows):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w',
            newline='',
            encoding='utf-8',
            dir=os.path.dirname(os.path.abspath(filename)),
            delete=False,
        ) as temporary_file:
            temporary_path = temporary_file.name
            writer = csv.DictWriter(temporary_file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary_path, filename)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.remove(temporary_path)


def archive_past_found_items():
    if not os.path.exists(FOUND_CSV):
        return

    with open(FOUND_CSV, mode='r', newline='', encoding='utf-8') as found_file:
        found_reader = csv.DictReader(found_file)
        found_fieldnames = found_reader.fieldnames or CSV_HEADERS
        found_rows = list(found_reader)

    cutoff_date = date.today() - timedelta(days=30)
    retained_rows = []
    archived_rows = []
    for row in found_rows:
        try:
            found_date = date.fromisoformat((row.get('Date') or '').strip())
        except ValueError:
            retained_rows.append(row)
            continue

        if found_date <= cutoff_date:
            archived_rows.append(row)
        else:
            retained_rows.append(row)

    if not archived_rows:
        return

    with open(ARCHIVED_FOUND_CSV, mode='r', newline='', encoding='utf-8') as archive_file:
        archive_reader = csv.DictReader(archive_file)
        archive_fieldnames = archive_reader.fieldnames or CSV_HEADERS
        existing_archived_rows = list(archive_reader)

    fieldnames = list(dict.fromkeys(archive_fieldnames + found_fieldnames))
    archived_ids = {
        row.get('ItemID')
        for row in existing_archived_rows
        if row.get('ItemID')
    }
    new_archived_rows = [
        row for row in archived_rows
        if not row.get('ItemID') or row.get('ItemID') not in archived_ids
    ]

    if new_archived_rows:
        write_csv_rows(
            ARCHIVED_FOUND_CSV,
            fieldnames,
            existing_archived_rows + new_archived_rows,
        )
    write_csv_rows(FOUND_CSV, found_fieldnames, retained_rows)


def init_csvs():
    for filename in [LOST_CSV, FOUND_CSV, ARCHIVED_FOUND_CSV]:
        if not os.path.exists(filename):
            with open(filename, mode='w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(CSV_HEADERS)
        else:
                ensure_csv_columns(filename)

init_csvs()
archive_past_found_items()


