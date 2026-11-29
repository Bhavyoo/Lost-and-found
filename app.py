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

# ==================== SECTION 3: Request hooks and error handling ====================
# Contributor: Aryan Yadav
@app.before_request
def archive_expired_found_items():
    archive_past_found_items()


@app.errorhandler(RequestEntityTooLarge)
def handle_large_upload(error):
    flash('The reference image must be 5 MB or smaller.', 'warning')
    if request.endpoint == 'report_lost':
        return render_template('report_lost.html'), 413
    if request.endpoint == 'report_found':
        return render_template('report_found.html', matches=None, submitted=False), 413
    return error


# ==================== SECTION 4: Image and contact validation ====================
# Contributor: Aryan Yadav
def save_reference_image(upload):
    if upload is None or not upload.filename:
        raise ValueError('Please attach a reference image.')

    extension = os.path.splitext(secure_filename(upload.filename))[1].lower()
    if extension not in IMAGE_SIGNATURES:
        raise ValueError('Use a JPG, PNG, or WebP image.')

    image_data = upload.read(MAX_IMAGE_SIZE + 1)
    if len(image_data) > MAX_IMAGE_SIZE:
        raise ValueError('The reference image must be 5 MB or smaller.')
    if not IMAGE_SIGNATURES[extension](image_data):
        raise ValueError('The selected file is not a valid image of the chosen type.')

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    filename = f'{uuid.uuid4().hex}{extension}'
    with open(os.path.join(UPLOAD_FOLDER, filename), 'xb') as image_file:
        image_file.write(image_data)
    return filename


def is_valid_phone(phone):
    return re.fullmatch(r'(?:\+?91[\s-]?)?[6-9]\d{9}', phone.strip()) is not None


def is_valid_email(email):
    return re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email.strip()) is not None

# ==================== SECTION 5: Matching and item retrieval ====================
# Contributor: Mishka Milan Singh
def calculate_match(found_desc, found_name):
    if not os.path.exists(LOST_CSV):
        return []
    
    lost_items = []
    with open(LOST_CSV, mode='r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row['Status'] == 'Active':
                lost_items.append(row)
                
    if not lost_items:
        return []
        
    found_text = f"{found_name} {found_desc}".lower()
    matches = []
    
    for item in lost_items:
        lost_text = f"{item['ItemName']} {item['Description']}".lower()
        # Use Python's built-in SequenceMatcher for text similarity
        score = difflib.SequenceMatcher(None, found_text, lost_text).ratio()
        
        if score > 0.15: # threshold
            item['Score'] = round(score * 100, 2)
            matches.append(item)
            
    matches = sorted(matches, key=lambda x: x['Score'], reverse=True)
    return matches[:3] # Top 3 matches


def read_items(filename, item_type):
    if not os.path.exists(filename):
        return []
    with open(filename, mode='r', encoding='utf-8') as f:
        items = list(csv.DictReader(f))
    for item in items:
        item['ItemType'] = item_type
    return items


def item_recency(item):
    value = item.get('PostedAt') or item.get('Date') or ''
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        try:
            return date.fromisoformat(value).toordinal() * 86400
        except ValueError:
            return 0


def get_all_items():
    items = read_items(LOST_CSV, 'lost') + read_items(FOUND_CSV, 'found')
    return sorted(items, key=item_recency, reverse=True)

# ==================== SECTION 6: Home and item browsing routes ====================
# Contributor: Aditi singh
@app.route('/')
def index():
    items = [item for item in get_all_items() if item.get('Status') == 'Active']
    category_counts = {
        value: sum(1 for item in items if item.get('Category') == value)
        for value, _, _ in ITEM_CATEGORIES
    }
    return render_template(
        'index.html',
        recent_items=items[:3],
        categories=ITEM_CATEGORIES,
        category_counts=category_counts,
    )


@app.route('/browse')
def browse_items():
    query = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()
    item_type = request.args.get('type', 'all').strip().lower()
    if item_type not in {'all', 'lost', 'found'}:
        item_type = 'all'

    items = get_all_items()
    if item_type != 'all':
        items = [item for item in items if item['ItemType'] == item_type]
    if category in {value for value, _, _ in ITEM_CATEGORIES}:
        items = [item for item in items if item.get('Category') == category]
    else:
        category = ''
    if query:
        search_query = query.casefold()
        items = [
            item for item in items
            if search_query in ' '.join(
                item.get(field, '') for field in ('ItemName', 'Category', 'Description', 'Location')
            ).casefold()
        ]

    return render_template(
        'browse.html',
        items=items,
        categories=ITEM_CATEGORIES,
        query=query,
        selected_category=category,
        selected_type=item_type,
    )

# ==================== SECTION 7: Lost and found report routes ====================
# Contributor: [Pragna Dhamija]
@app.route('/report-lost', methods=['GET', 'POST'])
def report_lost():
    if request.method == 'POST':
        item_name = request.form.get('item_name')
        category = request.form.get('category')
        description = request.form.get('description')
        location = request.form.get('location')
        date = request.form.get('date')
        phone = request.form.get('phone', '').strip()
        email = request.form.get('email', '').strip()
        if not is_valid_phone(phone):
            flash('Enter a valid number.', 'warning')
            return render_template('report_lost.html')
        if not is_valid_email(email):
            flash('Enter a valid email address.', 'warning')
            return render_template('report_lost.html')
        try:
            image = save_reference_image(request.files.get('image'))
        except ValueError as error:
            flash(str(error), 'warning')
            return render_template('report_lost.html')

        item_id = 'L_' + os.urandom(3).hex()
        
        with open(LOST_CSV, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                item_id, item_name, category, description, location, date,
                email or phone, 'Active', image, datetime.now().astimezone().isoformat(timespec='seconds'),
                phone, email,
            ])
            
        flash('Lost item reported successfully!', 'success')
        return redirect(url_for('browse_lost'))
    return render_template('report_lost.html')

@app.route('/report-found', methods=['GET', 'POST'])
def report_found():
    matches = []
    if request.method == 'POST':
        item_name = request.form.get('item_name')
        category = request.form.get('category')
        description = request.form.get('description')
        location = request.form.get('location')
        date = request.form.get('date')
        phone = request.form.get('phone', '').strip()
        email = request.form.get('email', '').strip()
        if not is_valid_phone(phone):
            flash('Enter a valid number.', 'warning')
            return render_template('report_found.html', matches=None, submitted=False)
        if not is_valid_email(email):
            flash('Enter a valid email address.', 'warning')
            return render_template('report_found.html', matches=None, submitted=False)
        try:
            image = save_reference_image(request.files.get('image'))
        except ValueError as error:
            flash(str(error), 'warning')
            return render_template('report_found.html', matches=None, submitted=False)

        item_id = 'F_' + os.urandom(3).hex()
        
        with open(FOUND_CSV, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                item_id, item_name, category, description, location, date,
                email or phone, 'Active', image, datetime.now().astimezone().isoformat(timespec='seconds'),
                phone, email,
            ])
            
        matches = calculate_match(description, item_name)
        if matches:
            flash(f'Found item logged! We found {len(matches)} potential matching lost item(s)!', 'warning')
        else:
            flash('Found item reported successfully!', 'success')
            
        return render_template('report_found.html', matches=matches, submitted=True)
        
    return render_template('report_found.html', matches=None, submitted=False)


# ==================== SECTION 8: Lost/found lists and item resolution ====================
# Contributor: [Pragna Dhamija]
@app.route('/browse-lost')
def browse_lost():
    items = []
    if os.path.exists(LOST_CSV):
        with open(LOST_CSV, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    return render_template('browse_lost.html', items=items)

@app.route('/browse-found')
def browse_found():
    items = []
    if os.path.exists(FOUND_CSV):
        with open(FOUND_CSV, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    return render_template('browse_found.html', items=items)

@app.route('/resolve/<item_type>/<item_id>')
def resolve_item(item_type, item_id):
    filename = LOST_CSV if item_type == 'lost' else FOUND_CSV
    rows = []
    if os.path.exists(filename):
        with open(filename, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row['ItemID'] == item_id:
                    row['Status'] = 'Resolved'
                rows.append(row)
                
        with open(filename, mode='w', newline='', encoding='utf-8') as f:
            if rows:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
                
    flash(f'Item {item_id} marked as resolved!', 'info')
    return redirect(url_for('browse_lost' if item_type == 'lost' else 'browse_found'))

if __name__ == '__main__':
    app.run(debug=True, port=5000)
