"""Independent verification of UCI Online Retail workbook using integral money units.

Run: python -B verify_workbook_independently.py "Online Retail.xlsx"
No portfolio model, exported JSON, or SQL is used here.
"""
import collections
from datetime import datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import zipfile


NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
EXCEL_EPOCH = datetime(1899, 12, 30)
PRICE_SCALE = 10000
PAIR = {"541431", "C541433"}


def tags(node, name):
    return node.iter(f"{NS}{name}")


def strings(archive):
    try:
        with archive.open("xl/sharedStrings.xml") as ss:
            return ["".join(node.text or "" for node in tags(item, "t")) for item in tags(ET.parse(ss).getroot(), "si")]
    except KeyError:
        return []


def decode_cells(row, shared):
    for c in tags(row, "c"):
        col = c.attrib["r"][:1]
        if c.get("t") == "inlineStr":
            yield col, "".join(t.text or "" for t in tags(c, "t"))
            continue
        value = c.findtext(f"{NS}v")
        if value is not None:
            yield col, shared[int(value)] if c.get("t") == "s" else value


def iter_workbook(path):
    with zipfile.ZipFile(path) as archive:
        shared = strings(archive)
        with archive.open("xl/worksheets/sheet1.xml") as sheet:
            events = ET.iterparse(sheet, events=("start", "end"))
            _, root = next(events)
            for event, elem in events:
                if event != "end" or elem.tag != f"{NS}row":
                    continue
                row = dict(decode_cells(elem, shared))
                row_num = int(elem.attrib["r"])
                if row_num == 1:
                    assert [row[c] for c in "ABCDEFGH"] == [
                        "InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate",
                        "UnitPrice", "CustomerID", "Country"
                    ], row
                elif row:
                    yield row_num, row
                elem.clear()
                root.clear()


def unit_price(raw):
    value = Decimal(raw) * PRICE_SCALE
    nearest = value.to_integral_value()
    # OOXML numeric roundoff like 0.71000000000000008 is a serialization detail.
    assert abs(value - nearest) < Decimal("0.00001"), raw
    return int(nearest)


def pounds(units):
    return format(Decimal(units) / PRICE_SCALE, "f")


def stats():
    return {
        "positive": 0, "cancel": 0, "positive_lines": 0, "cancel_lines": 0,
        "positive_ids": set(), "cancel_by_invoice": collections.Counter(),
        "cancel_by_product": collections.Counter(), "cancel_product_lines": collections.Counter(),
        "line_total_by_record_type": collections.Counter(),
    }


def summarize(group):
    pos, canc = group["positive"], group["cancel"]
    biggest = group["cancel_by_invoice"].most_common(5)
    return {
        "positive_pounds": pounds(pos),
        "cancellation_pounds": pounds(canc),
        "ratio_pct": str(Decimal(canc * 100) / pos) if pos else None,
        "positive_lines": group["positive_lines"],
        "positive_invoices": len(group["positive_ids"]),
        "cancellation_lines": group["cancel_lines"],
        "cancellation_invoices": len(group["cancel_by_invoice"]),
        "largest_5_cancelling_invoices": [(invoice, pounds(value)) for invoice, value in biggest],
        "largest_invoice_pct_of_cancel": str(Decimal(biggest[0][1] * 100) / canc) if canc else None,
        "biggest_five_invoice_pct_of_cancel": str(Decimal(sum(value for _, value in biggest) * 100) / canc) if canc else None,
        "highest_5_product_codes": [(stock, pounds(value), group["cancel_product_lines"][stock]) for stock, value in group["cancel_by_product"].most_common(5)],
        "signed_amount_by_row_class": {kind: pounds(value) for kind, value in group["line_total_by_record_type"].items()},
    }


def record(stats, invoice, stock, qty, price):
    value = qty * price
    if invoice.upper().startswith("C") and qty < 0 and price > 0:
        stats["cancel"] -= value
        stats["cancel_lines"] += 1
        stats["cancel_by_invoice"][invoice] -= value
        stats["cancel_by_product"][stock] -= value
        stats["cancel_product_lines"][stock] += 1
        return "cancellation"
    if invoice.isdecimal() and qty > 0 and price > 0:
        stats["positive"] += value
        stats["positive_lines"] += 1
        stats["positive_ids"].add(invoice)
        return "positive"
    if not invoice.isdecimal() and not invoice.upper().startswith("C"):
        return "nonstandard_invoice_id"
    if not price:
        return "zero_unit_price"
    if price < 0:
        return "negative_unit_price"
    return "quantity_or_invoice_prefix_mismatch"


def verify_export(path, report, workbook_cancellation_lines):
    def load(name):
        return json.loads((path / f"{name}.json").read_text(encoding="utf-8"), parse_float=Decimal)

    storage = load("index")
    months = report["months"]
    assert [entry["id"] for entry in storage["months"]] == list(months)[:-1]
    verified_lines = 0
    for month_data in storage["months"]:
        month = month_data["id"]
        expected = months[month]
        assert month_data["positiveValue"] == Decimal(expected["positive_pounds"])
        assert month_data["cancellationValue"] == Decimal(expected["cancellation_pounds"])
        assert month_data["cancellationInvoices"] == expected["cancellation_invoices"]
        assert month_data["cancellationLines"] == expected["cancellation_lines"]
        assert abs(month_data["ratio"] - Decimal(expected["ratio_pct"])) < Decimal("0.0000001")
        top_invoice, top_amount = expected["largest_5_cancelling_invoices"][0]
        assert month_data["largestInvoice"]["invoice"] == top_invoice
        assert month_data["largestInvoice"]["value"] == Decimal(top_amount)
        assert abs(month_data["topFiveShare"] - Decimal(expected["biggest_five_invoice_pct_of_cancel"])) < Decimal("0.0000001")
        detail = load(month)
        ids_seen = set()
        products = detail["products"]
        assert products == sorted(products, key=lambda p: (-p["value"], p["code"]))
        for product in products:
            lines = product["lines"]
            assert product["lineCount"] == len(lines)
            assert product["invoiceCount"] == len({row["invoice"] for row in lines})
            total = 0
            for row in lines:
                row_number = row["workbookRow"]
                assert row_number not in ids_seen
                ids_seen.add(row_number)
                raw = workbook_cancellation_lines[row_number]
                actual = (row["invoice"], row["code"], row["date"], row["quantity"], row["unitPrice"], row["description"])
                assert actual == raw, (month, row_number, raw, actual)
                assert row["code"] == product["code"] and row["date"].startswith(month)
                assert row["value"] == abs(row["quantity"] * row["unitPrice"])
                total += row["value"]
            assert product["value"] == total, product["code"]
        assert sum(row["value"] for row in products) == month_data["cancellationValue"]
        assert len(ids_seen) == month_data["cancellationLines"]
        verified_lines += len(ids_seen)
        if month != "2011-01":
            continue
        reduced = month_data["withoutPair"]
        expected_reduced = report["january_without_pair"]
        assert reduced["positiveValue"] == Decimal(expected_reduced["positive_pounds"])
        assert reduced["cancellationValue"] == Decimal(expected_reduced["cancellation_pounds"])
        assert reduced["cancellationInvoices"] == expected_reduced["cancellation_invoices"]
        assert reduced["cancellationLines"] == expected_reduced["cancellation_lines"]
        assert abs(reduced["ratio"] - Decimal(expected_reduced["ratio_pct"])) < Decimal("0.0000001")
    return {"months": len(storage["months"]), "line_rows": verified_lines, "january_sensitivity_checked": True}


def main(path, export=None):
    month_stats = collections.defaultdict(stats)
    product_only_months = collections.defaultdict(stats)
    row_types = collections.Counter()
    pair = []
    pair_keys = []
    examples = collections.defaultdict(list)
    nulls = collections.Counter()
    special_codes = collections.defaultdict(collections.Counter)
    without_pair = stats()
    without_pair_products = stats()
    all_values = collections.Counter()
    workbook_cancellation_lines = {}
    count = 0
    first, last = None, None

    for row_n, r in iter_workbook(path):
        count += 1
        invoice, stock, qty, serial, raw_price = (r[k] for k in "ABDEF")
        invoice, stock = invoice.strip().upper(), stock.strip().upper()
        for col in ("C", "G", "H"):
            if not r.get(col):
                nulls[col] += 1
        qty, price = int(qty), unit_price(raw_price)
        txn = EXCEL_EPOCH + timedelta(seconds=round(Decimal(serial) * 86400))
        first = txn if first is None else min(first, txn)
        last = txn if last is None else max(last, txn)
        month = txn.strftime("%Y-%m")
        group = month_stats[month]
        value = qty * price
        kind = record(group, invoice, stock, qty, price)
        if export and kind == "cancellation":
            workbook_cancellation_lines[row_n] = (invoice, stock, txn.isoformat(), qty, Decimal(price) / PRICE_SCALE, r.get("C", "").strip())
        if stock[:1].isdigit():
            record(product_only_months[month], invoice, stock, qty, price)
        row_types[kind] += 1
        group["line_total_by_record_type"][kind] += value
        all_values[kind] += value
        if kind in {"positive", "cancellation"} and not stock[:1].isdigit():
            special_codes[kind][stock] += value
        if invoice in PAIR:
            pair.append({"row": row_n, "InvoiceNo": invoice, "StockCode": stock,
                         "Description": r.get("C"), "Quantity": qty, "InvoiceDate": txn.isoformat(),
                         "UnitPrice": raw_price, "line_pounds": pounds(value)})
            pair_keys.append((r.get("G"), r.get("H")))
        elif month == "2011-01":
            record(without_pair, invoice, stock, qty, price)
            if stock[:1].isdigit():
                record(without_pair_products, invoice, stock, qty, price)
        if kind not in {"positive", "cancellation"} and len(examples[kind]) < 8:
            examples[kind].append((row_n, invoice, stock, r.get("C"), qty, raw_price))

    report = {
        "source_path": str(path), "data_rows": count, "first_timestamp": first.isoformat(),
        "last_timestamp": last.isoformat(), "missing_description_customer_country": nulls,
        "row_type_counts": row_types,
        "signed_type_value_pounds": {kind: pounds(value) for kind, value in all_values.items()},
        "excluded_row_examples": examples,
        "special_code_value_pounds": {kind: {stock: pounds(v) for stock, v in ctr.items()} for kind, ctr in special_codes.items()},
        "january_pair": pair,
        "pair_customer_and_country_fields_match": len(pair_keys) == 2 and pair_keys[0] == pair_keys[1] and all(pair_keys[0]),
        "january_without_pair": summarize(without_pair),
        "january_without_pair_numerically_prefixed_stock_only": summarize(without_pair_products),
        "months_numerically_prefixed_stock_only": {month: summarize(group) for month, group in sorted(product_only_months.items())},
        "months": {month: summarize(group) for month, group in sorted(month_stats.items())}
    }
    if export:
        report["export_verified"] = verify_export(export, report, workbook_cancellation_lines)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
