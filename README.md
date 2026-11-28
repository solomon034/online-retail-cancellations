# Recorded cancellations in online retail

January 2011 had the highest recorded cancellation value as a percentage of positive invoice value across the 12 complete months in this analysis. Its share was 19.00%. One £77,183.60 cancellation had a possible offsetting invoice for the same item and unit price. Excluding both entries moves January to third place at 8.82%. The source provides no explicit link between the invoices or reason for the cancellation.

The SQL and the case study show how the two invoice lines affect both sides of the calculation. The analysis uses public UK retail data from Daqing Chen’s [UCI Online Retail dataset](https://archive.ics.uci.edu/dataset/352/online%2Bretail), under CC BY 4.0. I used AI to help build the analysis and explorer.

[Open the interactive case study](https://samuelsvanegas.blogspot.com/2026/11/online-retail-cancellations.html)

[View the SQL](./analysis.sql) · [Follow the model](./model.html)

## Source and scope

Chen, D. (2015). *Online Retail* [Dataset]. UCI Machine Learning Repository. [Dataset and DOI](https://doi.org/10.24432/C5BW33) · [Original workbook download](https://archive.ics.uci.edu/static/public/352/online%2Bretail.zip) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

The workbook has 541,909 data rows and covers one UK-based online retailer. It runs from December 1, 2010 at 08:26 through December 9, 2011 at 12:50. The comparison covers December 2010 through November 2011. December 2011 stops on the ninth, so its partial total is excluded. A complete calendar month here means it falls within the source's coverage, with no assumption about trading on every day.

I used AI to help build the analysis and the explorer.

## What gets counted

| Measure | Line-level rule |
|---|---|
| Positive invoice value | Sum quantity × unit price on six-digit numeric invoices with positive quantity and price. |
| Recorded cancellation value | Sum absolute quantity × unit price on C-prefixed, six-digit invoices with negative quantity and positive price. |
| Cancellation rate | Cancellation value ÷ positive invoice value × 100 in the month the records were entered. |
| Concentration | Count distinct cancellation invoices, then divide the sum of the five largest invoices by the month's cancellation value. |

These are recorded invoice values in pounds. The rate describes this workbook's records by invoice month. It cannot establish when the original sale for each cancellation was booked, whether goods came back, or why an entry was canceled. It doesn't measure cash received, a cohort return rate, or net accounting revenue.

The model keeps eligible manual adjustments, fees and charges, including `M`, `AMAZONFEE`, `POST` and `DOT`. The product ranking uses stock codes, so these entries can appear next to merchandise and are identified as such. In June, the largest cancellation was a manual entry, making that treatment material.

The workbook has 2,515 zero-price lines and three A-prefixed bad-debt rows, which contribute to neither side of the ratio. Zero-price stock adjustments can include negative quantities. The same sign and invoice rules apply to every month. The model keeps each eligible workbook row even when its visible values repeat, since the source supplies no separate event key that establishes duplicate entry.

## January checks

Invoice C541433 accounted for **58.76%** of January’s cancellation value. Excluding it and the matching positive entry moves January to **8.82%**, third behind June 2011 and December 2010.

| Workbook row | Invoice | Date and time | Stock code | Quantity | Unit price | Signed extension |
|---:|---|---|---|---:|---:|---:|
| 61,621 | 541431 | January 18, 2011, 10:01 | 23166 | 74,215 | £1.04 | £77,183.60 |
| 61,626 | C541433 | January 18, 2011, 10:17 | 23166 | −74,215 | £1.04 | −£77,183.60 |

Both rows describe the same stock code and unit price. Their quantities are equal and opposite, and the second appears 16 minutes later. This is a traceable pair by its matching fields and timing. The workbook supplies no cancellation reason or original-invoice reference field to tell us what happened behind the entry.

| Period or scenario | Positive value | Cancellation value | Rate | Cancellation invoices | Largest invoice | Top five share |
|---|---:|---:|---:|---:|---|---:|
| January 2011 | £691,364.56 | £131,364.30 | 19.00% | 260 | C541433, £77,183.60 | 86.60% |
| January excluding the pair | £614,180.96 | £54,180.70 | 8.82% | 259 | C540117, £16,888.02 | 69.88% |
| June 2011 | £761,739.90 | £70,616.78 | 9.27% | 329 | C556445, £38,970.00 | 74.24% |
| December 2010 | £823,746.14 | £74,789.12 | 9.08% | 326 | C537630, £13,541.33 | 70.58% |

Exclude both invoices for the sensitivity check. Removing only C541433 would leave its positive counterpart in the denominator. Code 23166 falls out of January's cancellation ranking when the pair is removed. `AMAZONFEE` then ranks first at £33,341.73 across two cancellation invoices, followed by `M` at £5,213.31 and merchandise code 22423 at £1,058.10.

## Reproduce locally

Use Python 3.11 or newer, with `openpyxl` available. Python's SQLite library runs the SQL, so no separate server is needed. From this folder, pass the extracted workbook to the builder.

```powershell
python build_analysis.py "C:/path/to/Online Retail.xlsx"
```

The builder reads the workbook and writes the analysis to `data/index.json` and one JSON file per complete calendar month. To inspect the SQL views in a SQLite client, add `--database path/to/new-local.sqlite`. The files loaded by the browser contain invoice numbers, dates, stock codes, descriptions, quantities, prices and workbook row references. They omit customer IDs and country.

The builder keeps the workbook row number, standardizes invoice and stock-code text, and stores prices as integer units of 1/10,000 pound before multiplying. The SQL classifies rows, scopes months, creates the January comparison, aggregates invoice and product values, and ranks them. The explorer displays pounds rounded to two decimals where suitable. Invoice line drill-down can preserve fractional unit prices. Product descriptions use the most frequent nonblank label for that code in the selected month.

## Independent check

A separate workbook parser read the underlying Excel XML and recomputed the values with decimal arithmetic. It agreed with the SQL on all 12 complete months and January’s exclusion. It matched all 8,928 exported cancellation lines by workbook row and checked that their stock-code totals sum to the monthly cancellation values. The original workbook SHA-256 is `43465a06f2ccf7c8b5bd2892bc7defb52f97487934fe93b16ae4c3936424676d`.
