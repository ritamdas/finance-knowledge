# Fail-Forward Document Ingestion & Page-Audit Report

**Audit Timestamp:** 2026-12-22T15:02:44.587259+00:00  
**Pipeline Elapsed Time:** 598.14s  
**Audit Outcome:** **PASS (100% Page Coverage — Zero Pages Skipped)**  

## 1. High-Level Metrics

| Metric | Value |
|---|---|
| Discovered Source Documents | **496** |
| Documents Audited | **496** |
| Total Pages / Slides / Chunks Audited | **77,350** |
| Total Extracted Characters | **139,518,588** |
| Total Extracted Words | **23,485,608** |
| **Missing / Skipped Pages** | **0** |

## 2. Page Status Breakdown

| Status | Description | Count | % of Total |
|---|---|---|---|
| `blank` | Verified blank page/slide (zero text, confirmed visually blank) | **885** | 1.14% |
| `formula_suspect` | Scanned ClearScan / math pattern corruption detected | **2,459** | 3.18% |
| `low_text` | Low text count (1-99 chars, covers, dedication, diagram slides) | **1,774** | 2.29% |
| `ocr_needed` | Zero text extracted, contains scanned content or non-blank imagery | **4,441** | 5.74% |
| `ok` | Clean text extracted, passed all validation thresholds | **67,791** | 87.64% |

## 3. Flagged Documents (OCR Candidates or Verification Warnings)

The following documents contain pages flagged as `ocr_needed`, `formula_suspect`, or `error`:

| Document | Type | Pages | Status Breakdown | Flagged Page Numbers |
|---|---|---|---|---|
| `(Wiley Finance Series) Carol Alexander-Market Risk Analysis_ Quantitative Methods in Finance, Volume 1-John Wiley and Sons (2008).pdf` | `pdf` | 320 | blank: 9, formula_suspect: 227, low_text: 9 | Formula suspect: [33, 34, 35, 36, 37] |
| `08ceba70b1a9e8969c47f667a7a3de11_1543317creditrisk1.pdf` | `pdf` | 15 | formula_suspect: 1, low_text: 1 | Formula suspect: [11] |
| `0c35d86c9526748cf02516deb8bbb450_1543313fixedincome1.pdf` | `pdf` | 22 | formula_suspect: 5, low_text: 4 | Formula suspect: [11, 12, 13, 14, 18] |
| `119387_A_First_Course_in_Probability_8th_Edition.pdf` | `pdf` | 545 | formula_suspect: 265, low_text: 8, ocr_needed: 1 | OCR needed: [1]; Formula suspect: [21, 22, 23, 24, 25] |
| `17 Proven Currency Trading Strategies - How to Profit in the Forex Market 2013.pdf` | `pdf` | 274 | blank: 15, formula_suspect: 4, low_text: 1, ocr_needed: 1 | OCR needed: [1]; Formula suspect: [47, 87, 89, 174] |
| `5997158d2e3cbd743504709197ca513f_1543314fixedincome2.pdf` | `pdf` | 14 | formula_suspect: 1, low_text: 1 | Formula suspect: [9] |
| `85f4eff20857d0e5e7ff0b5cc80d522f_15433_20a_active_management.pdf` | `pdf` | 43 | formula_suspect: 3, low_text: 3 | Formula suspect: [23, 29, 30] |
| `8a208eb589a86bf1bc8d4bffda560900_1543310equityoption1.pdf` | `pdf` | 28 | formula_suspect: 6, low_text: 1 | Formula suspect: [8, 14, 15, 16, 17] |
| `A Complete Guide to Technical Trading Tactics - How to Profit Using Pivot Points, Candlesticks & Other Indicators 2004.pdf` | `pdf` | 287 | blank: 15, low_text: 2, ocr_needed: 1 | OCR needed: [1] |
| `Adventures of a Currency Trader - A Fable about Trading, Courage, and Doing the Right Thing 2007.pdf` | `pdf` | 241 | blank: 7, low_text: 3, ocr_needed: 1 | OCR needed: [1] |
| `Algorithmic Trading - Winning Strategies and Their Rationale 2013 - annotated.pdf` | `pdf` | 225 | blank: 10, low_text: 4, ocr_needed: 1 | OCR needed: [1] |
| `Algorithmic Trading - Winning Strategies and Their Rationale 2013.pdf` | `pdf` | 225 | blank: 10, low_text: 4, ocr_needed: 1 | OCR needed: [1] |
| `Algorithms for Interviews.pdf` | `pdf` | 111 | formula_suspect: 1, low_text: 1 | Formula suspect: [69] |
| `Amey_B-50_Submission_Report.pdf` | `pdf` | 1 | ocr_needed: 1 | OCR needed: [1] |
| `Attacking Currency Trends - How to Anticipate and Trade Big Moves in the Forex Market 2011.pdf` | `pdf` | 303 | blank: 9, low_text: 4, ocr_needed: 1 | OCR needed: [1] |
| `Beyond Candlesticks - New Japanese Charting Techniques Revealed 1994.pdf` | `pdf` | 277 | formula_suspect: 1, low_text: 4, ocr_needed: 1 | OCR needed: [1]; Formula suspect: [25] |
| `Book 1_Anu Learns To Save.pdf` | `pdf` | 30 | low_text: 9, ocr_needed: 2 | OCR needed: [1, 3] |
| `Book 2_Mani's Money.pdf` | `pdf` | 30 | low_text: 4, ocr_needed: 2 | OCR needed: [1, 3] |
| `Book 3_Vishrambu's Bus Journey.pdf` | `pdf` | 34 | low_text: 1, ocr_needed: 2 | OCR needed: [1, 3] |
| `Book 4_One And A Half Stories.pdf` | `pdf` | 30 | ocr_needed: 2 | OCR needed: [1, 3] |
| `Book 5_The Cake Shop.pdf` | `pdf` | 34 | ocr_needed: 2 | OCR needed: [1, 3] |
| `Boomerang - Travels in the New Third World 2012.pdf` | `pdf` | 396 | low_text: 5, ocr_needed: 1 | OCR needed: [2] |
| `Building Reliable Trading Systems - Tradable Strategies That Perform As They Backtest and Meet Your Risk-Reward Goals 2013.pdf` | `pdf` | 290 | formula_suspect: 21, low_text: 1 | Formula suspect: [10, 15, 38, 52, 72] |
| `C++_DESIGN_PATTERNS_AND_DERIVATIVES_PRICING.pdf` | `pdf` | 310 | blank: 2, formula_suspect: 4, low_text: 5 | Formula suspect: [19, 20, 129, 140] |
| `Candlestick Charting Explained 3rd edition 2006.pdf` | `pdf` | 552 | low_text: 28, ocr_needed: 1 | OCR needed: [1] |
| `Candlestick Charting For Dummies 2008.pdf` | `pdf` | 365 | blank: 4, formula_suspect: 11, low_text: 14, ocr_needed: 2 | OCR needed: [1, 365]; Formula suspect: [28, 30, 35, 60, 65] |
| `Candlestick and Pivot Point Trading Triggers - Setups for Stock, Forex, and Futures Markets CDR edition 2006.pdf` | `pdf` | 369 | blank: 13, low_text: 6, ocr_needed: 1 | OCR needed: [1] |
| `Come Into My Trading Room (Study Guide) 2002.pdf` | `pdf` | 210 | blank: 13, low_text: 5, ocr_needed: 1 | OCR needed: [1] |
| `Come Into My Trading Room - A Complete Guide to Trading 2002.pdf` | `pdf` | 322 | blank: 9, low_text: 7, ocr_needed: 1 | OCR needed: [1] |
| `Common Stocks and Uncommon Profits and Other Writings 2nd edition 2003.pdf` | `pdf` | 317 | blank: 5, ocr_needed: 312 | OCR needed: [1, 2, 3, 4, 5] |
| `Corporate Finance.pdf` | `pdf` | 19 | low_text: 7, ocr_needed: 4 | OCR needed: [1, 4, 8, 12] |
| `Cryptoassets - The Innovative Investor's Guide to Bitcoin and Beyond 2017.pdf` | `pdf` | 368 | formula_suspect: 7, low_text: 28, ocr_needed: 1 | OCR needed: [1]; Formula suspect: [2, 3, 4, 5, 9] |
| `Currency Strategy - The Practitioners Guide to Currency Investing, Hedging and Forecasting 2002.pdf` | `pdf` | 235 | blank: 9, low_text: 4, ocr_needed: 1 | OCR needed: [1] |
| `Currency Trading For Dummies 2nd edition 2011.pdf` | `pdf` | 332 | low_text: 7, ocr_needed: 6 | OCR needed: [1, 14, 78, 183, 273] |
| `D. Beazley, B.K. Jones - Python Cookbook, 3rd Edition. 2013.pdf` | `pdf` | 706 | blank: 8, formula_suspect: 201, low_text: 2 | Formula suspect: [27, 41, 42, 80, 81] |
| `Dave Landry on Swing Trading 2001.pdf` | `pdf` | 250 | ocr_needed: 250 | OCR needed: [1, 2, 3, 4, 5] |
| `David G. Luenberger-Investment Science-Oxford University Press (2009).pdf` | `pdf` | 510 | blank: 3, low_text: 6, ocr_needed: 4 | OCR needed: [2, 152, 276, 278] |
| `Day Trading For Dummies 2008.pdf` | `pdf` | 363 | blank: 4, formula_suspect: 34, low_text: 17, ocr_needed: 1 | OCR needed: [1]; Formula suspect: [32, 48, 49, 52, 56] |
| `Day Trading For Dummies 3rd edition 2014.pdf` | `pdf` | 363 | blank: 1, low_text: 8, ocr_needed: 1 | OCR needed: [1] |
| `Day Trading and Swing Trading the Currency Market - Technical and Fundamental Strategies to Profit from Market Moves 2nd edition 2008.pdf` | `pdf` | 307 | blank: 8, formula_suspect: 1, low_text: 3 | Formula suspect: [1] |
| `Day Trading the Currency Market - Technical and Fundamental Strategies To Profit from Market Swings 2005.pdf` | `pdf` | 120 | low_text: 1, ocr_needed: 1 | OCR needed: [1] |
| `Derivatives Forward and Futures.pdf` | `pdf` | 14 | low_text: 3, ocr_needed: 1 | OCR needed: [14] |
| `Derivatives Options.pdf` | `pdf` | 15 | low_text: 1, ocr_needed: 1 | OCR needed: [15] |
| `Designing-data-intensive-applications.pdf` | `pdf` | 613 | blank: 9, low_text: 1, ocr_needed: 2 | OCR needed: [220, 294] |
| `Dividends.pdf` | `pdf` | 9 | low_text: 2, ocr_needed: 1 | OCR needed: [1] |
| `EXCEL_C++.pdf` | `pdf` | 67 | formula_suspect: 1 | Formula suspect: [5] |
| `Encyclopedia of Chart Patterns 2nd edition 2005.pdf` | `pdf` | 1035 | blank: 9, low_text: 5, ocr_needed: 1 | OCR needed: [1] |
| `Essentials of Foreign Exchange Trading 2009.pdf` | `pdf` | 240 | blank: 5, formula_suspect: 2, low_text: 3, ocr_needed: 2 | OCR needed: [1, 240]; Formula suspect: [56, 182] |
| `Exceptional C++ - Herb Sutter.pdf` | `pdf` | 353 | blank: 1, formula_suspect: 4, low_text: 10 | Formula suspect: [39, 45, 94, 248] |
| `Expert Python Programming.pdf` | `pdf` | 372 | formula_suspect: 33, low_text: 10 | Formula suspect: [53, 71, 74, 81, 87] |
| `FM IAT-1 Question Paper.pdf` | `pdf` | 2 | ocr_needed: 2 | OCR needed: [1, 2] |
| `FM QB With MCQ.pdf` | `pdf` | 40 | ocr_needed: 40 | OCR needed: [1, 2, 3, 4, 5] |
| `FM Solved QB.pdf` | `pdf` | 40 | ocr_needed: 40 | OCR needed: [1, 2, 3, 4, 5] |
| `FM Techknowledge.pdf` | `pdf` | 185 | formula_suspect: 1, ocr_needed: 10 | OCR needed: [1, 2, 3, 4, 5]; Formula suspect: [75] |
| `FM_IAT-2.pdf` | `pdf` | 6 | ocr_needed: 6 | OCR needed: [1, 2, 3, 4, 5] |
| `FM_IAT-2_Question_Paper.pdf` | `pdf` | 2 | ocr_needed: 2 | OCR needed: [1, 2] |
| `FM_Module-1.pdf` | `pdf` | 1 | ocr_needed: 1 | OCR needed: [1] |
| `FM_Module-2.pdf` | `pdf` | 2 | ocr_needed: 2 | OCR needed: [1, 2] |
| `FM_Module-2.pdf` | `pdf` | 1 | ocr_needed: 1 | OCR needed: [1] |
| `FM_Module-3.pdf` | `pdf` | 1 | ocr_needed: 1 | OCR needed: [1] |
| `FM_Module-4.pdf` | `pdf` | 3 | ocr_needed: 3 | OCR needed: [1, 2, 3] |
| `FM_Module-5.pdf` | `pdf` | 1 | ocr_needed: 1 | OCR needed: [1] |
| `FM_Module-6.pdf` | `pdf` | 1 | ocr_needed: 1 | OCR needed: [1] |
| `FM_Numericals.pdf` | `pdf` | 13 | ocr_needed: 11 | OCR needed: [3, 4, 5, 6, 7] |
| `FM_Question_Bank.pdf` | `pdf` | 19 | ocr_needed: 19 | OCR needed: [1, 2, 3, 4, 5] |
| `Finance Management Introduction.pdf` | `pdf` | 10 | ocr_needed: 10 | OCR needed: [1, 2, 3, 4, 5] |
| `Finance_Management.pdf` | `pdf` | 2 | ocr_needed: 2 | OCR needed: [1, 2] |
| `Fm.pdf` | `pdf` | 3 | ocr_needed: 3 | OCR needed: [1, 2, 3] |
| `Fm_qb_Numericals.pdf` | `pdf` | 5 | ocr_needed: 5 | OCR needed: [1, 2, 3, 4, 5] |
| `Foreign Portfolio Investment.pdf` | `pdf` | 18 | low_text: 6, ocr_needed: 1 | OCR needed: [18] |
| `Forex Patterns and Probabilities - Trading Strategies for Trending and Range-Bound Markets 2007.pdf` | `pdf` | 271 | blank: 12, low_text: 6, ocr_needed: 1 | OCR needed: [1] |
| `Forex Trading Secrets - Trading Strategies for the Forex Market 2010.pdf` | `pdf` | 337 | formula_suspect: 18, low_text: 24 | Formula suspect: [44, 45, 53, 82, 83] |
| `Forex for Beginners - A Comprehensive Guide to Profiting from the Global Currency Markets 2012.pdf` | `pdf` | 255 | low_text: 4, ocr_needed: 1 | OCR needed: [1] |
| `Fundamentals of Financial Management _compressed.pdf` | `pdf` | 755 | formula_suspect: 2, low_text: 6, ocr_needed: 1 | OCR needed: [1]; Formula suspect: [592, 754] |
| `Getting Started in Candlestick Charting 2008.pdf` | `pdf` | 276 | blank: 15, low_text: 5, ocr_needed: 2 | OCR needed: [1, 276] |
| `Harmonic Trading, Volume One - Profiting from the Natural Order of the Financial Markets 2010.pdf` | `pdf` | 273 | low_text: 9, ocr_needed: 1 | OCR needed: [1] |
| `Harmonic Trading, Volume Two - Advanced Strategies for Profiting from the Natural Order of the Financial Markets 2010.pdf` | `pdf` | 289 | low_text: 7, ocr_needed: 1 | OCR needed: [1] |
| `High Probability Trading Strategies - Entry to Exit Tactics for the Forex, Futures, and Stock Markets 2008.pdf` | `pdf` | 290 | blank: 16, low_text: 4, ocr_needed: 1 | OCR needed: [1] |
| `How to Make Money in Stocks - A Winning System in Good Times and Bad 4th edition 2009.pdf` | `pdf` | 465 | low_text: 17, ocr_needed: 5 | OCR needed: [1, 462, 463, 464, 465] |
| `ISLR Seventh Printing.pdf` | `pdf` | 440 | blank: 7, formula_suspect: 27 | Formula suspect: [26, 33, 48, 80, 83] |
| `Indian Financial System, Institutions & Markets.pdf` | `pdf` | 47 | low_text: 8, ocr_needed: 4 | OCR needed: [1, 2, 10, 20] |
| `Inside the Currency Market - Mechanics, Valuation and Strategies 2011.pdf` | `pdf` | 328 | formula_suspect: 56, low_text: 1 | Formula suspect: [20, 38, 47, 50, 52] |
| `Intermarket Trading Strategies 2009.pdf` | `pdf` | 429 | blank: 23, formula_suspect: 2, low_text: 6, ocr_needed: 1 | OCR needed: [1]; Formula suspect: [51, 174] |
| `Introduction to C__ for Financial Engineer - Daniel J. Duffy.pdf` | `pdf` | 441 | blank: 20, formula_suspect: 17, low_text: 9 | Formula suspect: [201, 265, 266, 278, 303] |
| `Introduction to Quantitative Finance.pdf` | `pdf` | 748 | blank: 11, formula_suspect: 538, low_text: 4, ocr_needed: 1 | OCR needed: [462]; Formula suspect: [20, 21, 45, 46, 49] |
| `Irrational Exuberance (Revised and Expanded) 3rd edition 2016.pdf` | `pdf` | 393 | blank: 14, formula_suspect: 1, low_text: 8 | Formula suspect: [255] |
| `Irrational Exuberance 2000.pdf` | `pdf` | 319 | low_text: 23, ocr_needed: 1 | OCR needed: [1] |
| `Japanese Candlestick Charting Techniques - A Contemporary Guide to the Ancient Investment Techniques of the Far East 1991.pdf` | `pdf` | 331 | blank: 15, low_text: 5, ocr_needed: 3 | OCR needed: [1, 33, 185] |
| `Japanese Candlestick Charting Techniques 2nd edition 2001.pdf` | `pdf` | 298 | ocr_needed: 298 | OCR needed: [1, 2, 3, 4, 5] |
| `Java Puzzlers_ Traps, Pitfalls, and Corner Cases [Bloch & Gafter 2005-07-04].pdf` | `pdf` | 300 | low_text: 9, ocr_needed: 1 | OCR needed: [137] |
| `Jesse Livermore - World's Greatest Stock Trader 2001.pdf` | `pdf` | 334 | blank: 9, low_text: 4, ocr_needed: 1 | OCR needed: [1] |
| `Long-Term Secrets to Short-Term Trading 1999.pdf` | `pdf` | 255 | low_text: 12, ocr_needed: 1 | OCR needed: [1] |
| `M. Y. KHAN - MANAGEMENT ACCOUNTING AND FINANCIAL ANALYSIS for CA Final Examination (2015, McGraw-Hill Education) - libgen.lc.pdf` | `pdf` | 1270 | formula_suspect: 2, low_text: 2 | Formula suspect: [728, 976] |
| `Mastering the Trade - Proven Techniques for Profiting from Intraday and Swing Trading Setups 2006.pdf` | `pdf` | 213 | ocr_needed: 213 | OCR needed: [1, 2, 3, 4, 5] |
| `Mastering the Trade - Proven Techniques for Profiting from Intraday and Swing Trading Setups 2006.pdf (1).pdf` | `pdf` | 406 | low_text: 97, ocr_needed: 309 | OCR needed: [1, 2, 3, 4, 5] |
| `Mastering the Trade - Proven Techniques for Profiting from Intraday and Swing Trading Setups 2nd edition 2012 (1) - annotated.pdf` | `pdf` | 525 | low_text: 101, ocr_needed: 1 | OCR needed: [1] |
| `Mastering the Trade - Proven Techniques for Profiting from Intraday and Swing Trading Setups 2nd edition 2012 (1) - annotated.pdf` | `pdf` | 525 | low_text: 101, ocr_needed: 1 | OCR needed: [1] |
| `Mastering the Trade - Proven Techniques for Profiting from Intraday and Swing Trading Setups 2nd edition 2012 (1).pdf` | `pdf` | 525 | low_text: 101, ocr_needed: 1 | OCR needed: [1] |
| `Mastering the Trade - Proven Techniques for Profiting from Intraday and Swing Trading Setups 2nd edition 2012.pdf` | `pdf` | 4029 | blank: 2, low_text: 137, ocr_needed: 296 | OCR needed: [1, 2, 235, 242, 248] |
| `Mathematics for Machine Learning.pdf` | `pdf` | 417 | blank: 6, formula_suspect: 105, low_text: 1 | Formula suspect: [13, 29, 30, 31, 32] |

*(and 90 more flagged documents; see ingestion_summary.json for full list)*

## 4. Fail-Forward Verification & Next Steps

- **Fail-forward guarantee:** Single-page exceptions never abort the document.
- **Zero pages skipped:** Every physical page in the PDF / slide in PPTX / chunk in TXT has a guaranteed record.
- **Step 2 (Local Tesseract):** Pluggable OCR is ready to run targeted re-extraction on the flagged `ocr_needed` and `formula_suspect` pages.
