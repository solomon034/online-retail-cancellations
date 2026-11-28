"""Read Daqing Chen's UCI workbook, run the SQL, and export the staged explorer data."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3

from openpyxl import load_workbook


DIRECTORY = Path(__file__).resolve().parent
UNITS_PER_POUND = 10_000
SOURCE_URL = "https://archive.ics.uci.edu/dataset/352/online%2Bretail"
WORKBOOK_URL = "https://archive.ics.uci.edu/static/public/352/online%2Bretail.zip"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
PAIR = ("541431", "C541433")
EXPECTED_COLUMNS = (
    "InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate",
    "UnitPrice", "CustomerID", "Country"
)


def load_source(database, source):
    database.execute("""
        CREATE TABLE raw_invoice_lines (
            workbook_row INTEGER PRIMARY KEY,
            invoice TEXT NOT NULL,
            stock_code TEXT NOT NULL,
            description TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            invoice_date TEXT NOT NULL,
            price_units INTEGER NOT NULL
        )
    """)
    workbook = load_workbook(source, read_only=True, data_only=True)
    try:
        sheet = workbook["Online Retail"]
        rows = sheet.iter_rows(values_only=True)
        if next(rows) != EXPECTED_COLUMNS:
            raise ValueError("Workbook columns do not match the UCI Online Retail source.")

        def normalize():
            for row_number, row in enumerate(rows, 2):
                invoice, code, description, quantity, date, price, _, _ = row
                price_units = Decimal(str(price)) * UNITS_PER_POUND
                if price_units != price_units.to_integral_value():
                    raise ValueError(f"Price precision exceeds 1/10,000 GBP at row {row_number}.")
                yield (row_number, str(invoice).strip().upper(), str(code).strip().upper(),
                       str(description or "").strip(), quantity, date.isoformat(timespec="seconds"),
                       int(price_units))

        database.executemany("INSERT INTO raw_invoice_lines VALUES (?, ?, ?, ?, ?, ?, ?)", normalize())
    finally:
        workbook.close()
    database.commit()


def pounds(units):
    return units / UNITS_PER_POUND


def line(row, with_product=False):
    result = {
        "workbookRow": row["workbook_row"],
        "invoice": row["invoice"],
        "date": row["invoice_date"],
        "quantity": row["quantity"],
        "unitPrice": pounds(row["price_units"]),
        "value": pounds(row["value_units"])
    }
    if with_product:
        result.update(code=row["stock_code"], description=row["description"])
    return result


def summary(row):
    return {
        "positiveValue": pounds(row["positive_units"]),
        "cancellationValue": pounds(row["cancellation_units"]),
        "cancellationInvoices": row["cancellation_invoices"],
        "cancellationLines": row["cancellation_lines"],
        "largestInvoice": {
            "invoice": row["largest_invoice"],
            "value": pounds(row["largest_invoice_units"])
        },
        "topFiveShare": row["top_five_share"],
        "ratio": row["rate"]
    }


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def export(database, output, workbook):
    metadata = database.execute("""
        SELECT min(invoice_date) AS start, max(invoice_date) AS end, count(*) AS rows
        FROM raw_invoice_lines
    """).fetchone()
    month_rows = list(database.execute("SELECT * FROM monthly_summary ORDER BY month, scenario"))
    months = [{"id": row["month"], **summary(row)} for row in month_rows if row["scenario"] == "recorded"]
    january = next(row for row in months if row["id"] == "2011-01")
    january["withoutPair"] = summary(next(row for row in month_rows if row["scenario"] == "without_pair"))

    groups = defaultdict(list)
    labels = defaultdict(Counter)
    for row in database.execute("""
        SELECT * FROM complete_month_lines
        WHERE category = 'cancellation'
        ORDER BY month, stock_code, workbook_row
    """):
        key = row["month"], row["stock_code"]
        groups[key].append(line(row, with_product=True))
        if row["description"]:
            labels[key][row["description"]] += 1

    ranked = defaultdict(list)
    for row in database.execute("""
        SELECT * FROM cancellation_products
        WHERE scenario = 'recorded'
        ORDER BY month, product_rank
    """):
        key = row["month"], row["stock_code"]
        descriptions = labels[key].most_common(1)
        ranked[row["month"]].append({
            "code": row["stock_code"],
            "description": descriptions[0][0] if descriptions else "",
            "value": pounds(row["value_units"]),
            "lineCount": row["line_count"],
            "invoiceCount": row["invoice_count"],
            "lines": groups[key]
        })

    pair_rows = list(database.execute("""
        SELECT * FROM classified_lines WHERE invoice IN (?, ?) ORDER BY workbook_row
    """, PAIR))
    with workbook.open("rb") as workbook_file:
        workbook_digest = hashlib.file_digest(workbook_file, "sha256").hexdigest()
    source = {
        "title": "Online Retail",
        "author": "Daqing Chen",
        "sourceUrl": SOURCE_URL,
        "workbookUrl": WORKBOOK_URL,
        "licenseUrl": LICENSE_URL,
        "dateStart": metadata["start"][:10],
        "dateEnd": metadata["end"][:10],
        "rowCount": metadata["rows"],
        "workbookSha256": workbook_digest
    }
    index = {
        "source": source,
        "months": months,
        "pair": {
            "positive": [line(row, with_product=True) for row in pair_rows if row["invoice"] == PAIR[0]],
            "cancellation": [line(row, with_product=True) for row in pair_rows if row["invoice"] == PAIR[1]]
        }
    }
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "index.json", index)
    for month, products in ranked.items():
        write_json(output / f"{month}.json", {"id": month, "products": products})
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path, help="Path to the original UCI Online Retail.xlsx")
    parser.add_argument("--output", default=DIRECTORY / "data", type=Path)
    parser.add_argument("--database", type=Path, help="Optional new SQLite file to inspect with a SQL client")
    args = parser.parse_args()
    if args.database and args.database.exists():
        parser.error("--database must be a new path")
    database = sqlite3.connect(args.database or ":memory:")
    database.row_factory = sqlite3.Row
    with database:
        load_source(database, args.workbook)
        database.executescript((DIRECTORY / "analysis.sql").read_text(encoding="utf-8"))
        index = export(database, args.output, args.workbook)
    print(f"Read {index['source']['rowCount']:,} source rows, {index['source']['dateStart']} to {index['source']['dateEnd']}.")
    for month in sorted(index["months"], key=lambda month: month["ratio"], reverse=True):
        print(f"{month['id']} | GBP {month['positiveValue']:,.2f} positive | GBP {month['cancellationValue']:,.2f} cancelled"
              f" | {month['ratio']:.2f}% | {month['cancellationInvoices']:,} invoices"
              f" | {month['topFiveShare']:.1f}% top five")


if __name__ == "__main__":
    main()
