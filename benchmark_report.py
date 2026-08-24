#!/usr/bin/env python3
"""Create a color-coded pivot-table PDF from benchmark CSV results."""

import argparse
import csv
import io
import math
from collections import defaultdict
from pathlib import Path


GREEN = (0.0, 0.65, 0.0)
WHITE = (1.0, 1.0, 1.0)
RED = (0.85, 0.0, 0.0)
BLACK = (0.0, 0.0, 0.0)

FONT_SIZE = 5.25
BORDER_WIDTH = 0.5
REGULAR_FONT = "F1"
BOLD_FONT = "F2"
DIGIT_WIDTH = 556
HELVETICA_WIDTHS = {".": 278, "-": 333, " ": 278}


def parse_fields(value):
    return [field for field in value.split(",") if field]


def parse_baseline(value):
    if "=" not in value:
        raise argparse.ArgumentTypeError("baseline must be FIELD=VALUE")
    field, expected = value.split("=", 1)
    if not field:
        raise argparse.ArgumentTypeError("baseline field cannot be empty")
    return field, expected


def sort_key(key):
    """Order pivot keys field by field, comparing numbers numerically."""
    ordered = []
    for value in key:
        try:
            ordered.append((0, float(value), ""))
        except (TypeError, ValueError):
            ordered.append((1, 0.0, value))
    return ordered


def matched_fields(column_keys, baseline_index, baseline_value):
    """Indexes of the column fields a cell and its baseline must agree on: every
    field except the baseline one that has more than one value among the
    baseline columns. A field the baseline never varies (a setting only the
    other values of the baseline field use) is ignored, so cells using it are
    still compared to the baseline of the fields that do vary."""
    baseline_keys = [key for key in column_keys if key[baseline_index] == baseline_value]
    return tuple(
        index
        for index in range(len(baseline_keys[0]) if baseline_keys else 0)
        if index != baseline_index and len({key[index] for key in baseline_keys}) > 1
    )


def matched_values(column_key, indexes):
    return tuple(column_key[index] for index in indexes)


def read_rows(filename, separator):
    if len(separator) != 1:
        raise ValueError("separator must be exactly one character")
    with open(filename, newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source, delimiter=separator))


def make_pivot(records, row_fields, column_fields, aggregate_field, baseline):
    required = set(row_fields + column_fields + [aggregate_field, baseline[0]])
    if not records:
        raise ValueError("input contains no data rows")
    missing = required.difference(records[0])
    if missing:
        raise ValueError("unknown field(s): " + ", ".join(sorted(missing)))

    values = defaultdict(list)
    for record in records:
        try:
            value = float(record[aggregate_field])
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"non-numeric {aggregate_field!r} value: {record[aggregate_field]!r}"
            ) from error
        values[
            tuple(record[field] for field in row_fields),
            tuple(record[field] for field in column_fields),
        ].append(value)

    row_keys = sorted({row_key for row_key, _ in values}, key=sort_key)
    column_keys = sorted({column_key for _, column_key in values}, key=sort_key)
    averages = {key: sum(numbers) / len(numbers) for key, numbers in values.items()}

    baseline_field, baseline_value = baseline
    try:
        baseline_index = column_fields.index(baseline_field)
    except ValueError as error:
        raise ValueError("baseline field must be one of the column fields") from error

    indexes = matched_fields(column_keys, baseline_index, baseline_value)
    matching = defaultdict(list)
    for (row_key, column_key), average in averages.items():
        if column_key[baseline_index] == baseline_value:
            matching[row_key, matched_values(column_key, indexes)].append(average)
    baselines = {key: sum(numbers) / len(numbers) for key, numbers in matching.items()}
    baseline_values = {
        (row_key, column_key): baselines[row_key, matched_values(column_key, indexes)]
        for row_key in row_keys
        for column_key in column_keys
        if (row_key, matched_values(column_key, indexes)) in baselines
    }

    return row_keys, column_keys, averages, baseline_values


def color_for_ratio(ratio):
    ratio = max(0.0, min(2.0, ratio))
    start, end, fraction = (
        (GREEN, WHITE, ratio) if ratio <= 1 else (WHITE, RED, ratio - 1)
    )
    return tuple(start[i] + (end[i] - start[i]) * fraction for i in range(3))


def pdf_escape(text):
    return str(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text(value, font=REGULAR_FONT):
    """Show text in black, undoing any fill color left by a cell background."""
    black = " ".join(f"{component:.3f}" for component in BLACK)
    return f"/{font} {FONT_SIZE:g} Tf {black} rg (" + pdf_escape(value) + ") Tj"


def text_width(value):
    """Width of the shown text in points. Helvetica glyphs are measured in
    thousandths of the font size; averaged values only use digits, which are all
    as wide as DIGIT_WIDTH, and the few narrower characters listed below."""
    return (
        sum(HELVETICA_WIDTHS.get(character, DIGIT_WIDTH) for character in str(value))
        * FONT_SIZE
        / 1000
    )


def pdf_document(page_streams, width, height):
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        None,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
    ]
    page_ids = []
    for stream in page_streams:
        content_id = len(objects) + 1
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        )
        page_ids.append(len(objects) + 1)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}]"
            f" /Resources << /Font << /{REGULAR_FONT} 3 0 R /{BOLD_FONT} 4 0 R >> >>"
            f" /Contents {content_id} 0 R >>".encode()
        )
    objects[1] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{page} 0 R' for page in page_ids)}]"
        f" /Count {len(page_ids)} >>"
    ).encode()

    result = io.BytesIO()
    result.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, object_data in enumerate(objects, 1):
        offsets.append(result.tell())
        result.write(f"{number} 0 obj\n".encode() + object_data + b"\nendobj\n")
    xref = result.tell()
    result.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        result.write(f"{offset:010d} 00000 n \n".encode())
    result.write(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return result.getvalue()


def label_cells(values, previous, count):
    """One cell per row field, blanking a value only when it and every field
    printed before it repeat the previous row."""
    cells = [
        ""
        if previous is not None and previous[: number + 1] == values[: number + 1]
        else value
        for number, value in enumerate(values)
    ]
    return cells + [""] * (count - len(cells))


def merge_blanks(cells, first):
    """Merge every blank cell at or after index `first` into the cell it repeats,
    returning how many cells each of the remaining cells spans."""
    spans = {}
    anchor = None
    for number, cell in enumerate(cells):
        if anchor is not None and cell == "":
            spans[anchor] += 1
        else:
            spans[number] = 1
            anchor = number if number >= first else None
    return spans


def merged_cells(rows, label_columns, header_count):
    """Merge each blank header cell with the cell in the previous column and each
    blank label cell with the cell in the previous row, returning the number of
    columns and rows spanned by every cell that is still drawn."""
    spans = {
        (row_number, column_number): (1, 1)
        for row_number, cells in enumerate(rows[header_count:], header_count)
        for column_number in range(label_columns, len(cells))
    }
    for row_number, cells in enumerate(rows[:header_count]):
        for column_number, columns in merge_blanks(cells, label_columns).items():
            spans[row_number, column_number] = (columns, 1)
    for column_number in range(label_columns):
        column = [cells[column_number] for cells in rows[header_count:]]
        for row_number, rows_spanned in merge_blanks(column, 0).items():
            spans[row_number + header_count, column_number] = (1, rows_spanned)
    return spans


def header_rows(row_fields, column_fields, column_keys, label_columns):
    """Build one header row per column field, repeating a value whenever it or one
    of the fields printed above it changes."""
    rows = []
    for index in range(len(column_fields)):
        cells = (
            label_cells(row_fields, None, label_columns)
            if index == 0
            else [""] * label_columns
        )
        previous = None
        for column_key in column_keys:
            group = column_key[: index + 1]
            cells.append("" if group == previous else column_key[index])
            previous = group
        rows.append(cells)
    return rows


def write_pdf(filename, row_fields, column_fields, averages, baseline_values, row_keys, column_keys):
    width, height, margin, row_height = 792, 612, 24, 10.72
    label_columns = max(1, len(row_fields))
    label_width = max(110, (width - 2 * margin) * 0.28)
    field_width = label_width / label_columns
    column_width = (width - 2 * margin - label_width) / max(1, len(column_keys))
    header = header_rows(row_fields, column_fields, column_keys, label_columns)
    rows_per_page = max(1, math.floor((height - 2 * margin) / row_height) - len(header))
    pages = []

    for start in range(0, len(row_keys), rows_per_page):
        commands = [
            f"{BORDER_WIDTH:g} w",
            f"BT {margin} {height - margin - 10} Td {text('Average ' + ' / '.join(column_fields))} ET",
        ]
        table = [(None, cells) for cells in header]
        previous_key = None
        for row_key in row_keys[start : start + rows_per_page]:
            cells = label_cells(row_key, previous_key, label_columns)
            for column_key in column_keys:
                average = averages.get((row_key, column_key))
                cells.append("" if average is None else f"{average:.1f}")
            table.append((row_key, cells))
            previous_key = row_key
        spans = merged_cells([cells for _, cells in table], label_columns, len(header))
        for row_number, (row_key, cells) in enumerate(table):
            y = height - margin - 28 - row_number * row_height
            x = margin
            for column_number, cell in enumerate(cells):
                cell_width = field_width if column_number < label_columns else column_width
                span = spans.get((row_number, column_number))
                if span is None:
                    x += cell_width
                    continue
                columns_spanned, rows_spanned = span
                box_width = cell_width * columns_spanned
                box_height = row_height * rows_spanned
                box_y = y - row_height * (rows_spanned - 1)
                averaged = row_key is not None and column_number >= label_columns
                if averaged:
                    column_key = column_keys[column_number - label_columns]
                    average = averages.get((row_key, column_key))
                    baseline = baseline_values.get((row_key, column_key))
                    if average is not None and baseline not in (None, 0):
                        red, green, blue = color_for_ratio(average / baseline)
                        commands.append(f"{red:.3f} {green:.3f} {blue:.3f} rg {x:.2f} {box_y:.2f} {box_width:.2f} {box_height:.2f} re f")
                commands.append(f"0 0 0 RG {x:.2f} {box_y:.2f} {box_width:.2f} {box_height:.2f} re S")
                text_x = x + cell_width - 2 - text_width(cell) if averaged else x + 2
                font = REGULAR_FONT if averaged else BOLD_FONT
                commands.append(f"BT {text_x:.2f} {y + 5:.2f} Td {text(cell, font)} ET")
                x += cell_width
        pages.append("\n".join(commands).encode("ascii", "replace"))
    Path(filename).write_bytes(pdf_document(pages, width, height))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="input CSV file")
    parser.add_argument("output", help="output PDF file")
    parser.add_argument("--separator", default=" ", help="one-character CSV separator (default: space)")
    parser.add_argument("--rows", required=True, type=parse_fields, help="comma-separated row fields")
    parser.add_argument("--columns", required=True, type=parse_fields, help="comma-separated column fields")
    parser.add_argument("--aggregate", required=True, help="numeric field averaged in cells")
    parser.add_argument("--baseline", required=True, type=parse_baseline, metavar="FIELD=VALUE")
    args = parser.parse_args(argv)
    records = read_rows(args.input, args.separator)
    pivot = make_pivot(records, args.rows, args.columns, args.aggregate, args.baseline)
    write_pdf(args.output, args.rows, args.columns, *pivot[2:], pivot[0], pivot[1])


if __name__ == "__main__":
    main()
