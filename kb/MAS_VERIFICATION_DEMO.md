# MAS T-1 vs T Market-Value Verification Report

### Position Verification: `POS-US-UST10Y` (US10Y Treasury Note)
- **Asset Class:** `fixed_income` | **Jurisdiction:** `US` | **Currency:** `USD` | **As Of:** `2026-12-22`
- **Reference Rate:** `SOFR` (RFR, day count `ACT/360`, jurisdiction `US`)
- **Observed ΔMV (T - T-1):** `30,500.00 USD`
- **Attributed ΔMV:** `30,520.00 USD`
- **Unexplained Residual:** `-20.00 USD` (0.07%)
- **Confidence:** **`Confirmed`**

| Driver | Amount | Formula (from KB) | Top Evidence Sources |
|---|---:|---|---|
| `ir_dv01` | 28,400.00 | `-DV01 * dY_bp  or  Rho * dr` | fixed_income_securities.txt (1052), Bruce Tuckman Fixed Income Seucrities.pdf (574), chapter_11_dv01_pv01_definitions_computation.md (390) |
| `gamma_convexity` | 950.00 | `0.5 * Gamma * (dS)^2  or  0.5 * Convexity * (dy)^2 * PV` | fixed_income_securities.txt (557), Ch06HullFundamentals9thEd.pptx (384), chapter_13_convexity.md (356) |
| `carry_accrual` | 1,050.00 | `Accrued_t - Accrued_t_minus_1 + Coupon_Paid + Dividend - Funding_Cost` | fixed_income_securities.txt (636), Options, Futures and Other Derivatives 8th John Hull.pdf (561), Options Futures and Other Derivatives by John C Hull.PDF (547) |
| `roll_down` | 120.00 | `PV(curve_t_minus_1, t) - PV(curve_t_minus_1, t_minus_1) - Carry` | fixed_income_securities.txt (111), chapter_28_basis_trades.md (96), chapter_07_bond_return_decomposition.md (90) |
**Primary Drivers Not Reported (0/omitted):** `corporate_action_lifecycle`, `credit_cs01`, `fx_translation`, `theta_time_decay`

### Position Verification: `POS-EMEA-EQOPT` (SX5E 3M Call Option)
- **Asset Class:** `options` | **Jurisdiction:** `EMEA` | **Currency:** `EUR` | **As Of:** `2026-12-22`
- **Reference Rate:** `ESTR` (RFR, day count `ACT/360`, jurisdiction `EMEA`)
- **Observed ΔMV (T - T-1):** `68,200.00 EUR`
- **Attributed ΔMV:** `68,100.00 EUR`
- **Unexplained Residual:** `100.00 EUR` (0.15%)
- **Confidence:** **`Confirmed`**

| Driver | Amount | Formula (from KB) | Top Evidence Sources |
|---|---:|---|---|
| `price_spot_delta` | 52,000.00 | `Delta * dS` | Ch06HullFundamentals9thEd.pptx (853), Options, Futures and Other Derivatives 8th John Hull.pdf (655), Options Futures and Other Derivatives by John C Hull.PDF (538) |
| `gamma_convexity` | 6,400.00 | `0.5 * Gamma * (dS)^2  or  0.5 * Convexity * (dy)^2 * PV` | fixed_income_securities.txt (557), Ch06HullFundamentals9thEd.pptx (384), chapter_13_convexity.md (356) |
| `vol_vega` | 13,800.00 | `Vega * dSigma + Vanna * dS * dSigma + 0.5 * Volga * (dSigma)^2` | Ch06HullFundamentals9thEd.pptx (676), Options Futures and Other Derivatives by John C Hull.PDF (298), Options, Futures and Other Derivatives 8th John Hull.pdf (293) |
| `theta_time_decay` | -4,100.00 | `Theta * dt` | Ch06HullFundamentals9thEd.pptx (540), Options Futures and Other Derivatives by John C Hull.PDF (89), Options, Futures and Other Derivatives 8th John Hull.pdf (87) |
**Primary Drivers Not Reported (0/omitted):** `carry_accrual`, `corporate_action_lifecycle`, `fx_translation`, `ir_dv01`, `margin_collateral`

### Position Verification: `POS-US-WTIFUT` (CL Feb27 WTI Crude Future)
- **Asset Class:** `futures_forwards` | **Jurisdiction:** `US` | **Currency:** `USD` | **As Of:** `2026-12-22`
- **Observed ΔMV (T - T-1):** `-42,500.00 USD`
- **Attributed ΔMV:** `-42,500.00 USD`
- **Unexplained Residual:** `0.00 USD` (0.00%)
- **Confidence:** **`Confirmed`**

| Driver | Amount | Formula (from KB) | Top Evidence Sources |
|---|---:|---|---|
| `price_spot_delta` | -45,000.00 | `Delta * dS` | Ch06HullFundamentals9thEd.pptx (853), Options, Futures and Other Derivatives 8th John Hull.pdf (655), Options Futures and Other Derivatives by John C Hull.PDF (538) |
| `commodity_curve` | 2,800.00 | `F = S * exp((r + u - y) * T)` | Options Futures and Other Derivatives by John C Hull.PDF (70), Options, Futures and Other Derivatives 8th John Hull.pdf (69), chapter_04_money_market_building_blocks.md (48) |
| `margin_collateral` | -300.00 | `VM_t - VM_t_minus_1 + IM_Funding + Collateral_Haircut_Adj` | fixed_income_securities.txt (666), the-handbook-of-financial-instruments-fabozzi.pdf (414), (Wiley Finance) John C. Hull-Risk Management and Financial Institutions-Wiley (2015).pdf (398) |
**Primary Drivers Not Reported (0/omitted):** `carry_accrual`, `corporate_action_lifecycle`, `fx_translation`, `ir_dv01`, `roll_down`

### Position Verification: `POS-APAC-XCCY` (USD/JPY 5Y Cross-Currency Swap)
- **Asset Class:** `rates_derivatives` | **Jurisdiction:** `APAC` | **Currency:** `JPY` | **As Of:** `2026-12-22`
- **Reference Rate:** `TONA` (RFR, day count `ACT/365F`, jurisdiction `APAC`)
- **Observed ΔMV (T - T-1):** `3,250,000.00 JPY`
- **Attributed ΔMV:** `3,130,000.00 JPY`
- **Unexplained Residual:** `120,000.00 JPY` (3.69%)
- **Confidence:** **`Strong`**

| Driver | Amount | Formula (from KB) | Top Evidence Sources |
|---|---:|---|---|
| `ir_dv01` | 1,200,000.00 | `-DV01 * dY_bp  or  Rho * dr` | fixed_income_securities.txt (1052), Bruce Tuckman Fixed Income Seucrities.pdf (574), chapter_11_dv01_pv01_definitions_computation.md (390) |
| `fx_translation` | 1,900,000.00 | `MV_local * (FX_t - FX_t_minus_1) + FX_Delta * dFX` | chapter_02_time_value_discount_factors_replication.md (800), Options Futures and Other Derivatives by John C Hull.PDF (235), Options, Futures and Other Derivatives 8th John Hull.pdf (222) |
| `xva_adjustment` | -120,000.00 | `dXVA = dCVA + dDVA + dFVA + dMVA + dKVA` | chapter_34_xva_overview.md (406), chapter_32_counterparty_exposure_basics.md (212), (Wiley Finance) John C. Hull-Risk Management and Financial Institutions-Wiley (2015).pdf (209) |
| `carry_accrual` | 150,000.00 | `Accrued_t - Accrued_t_minus_1 + Coupon_Paid + Dividend - Funding_Cost` | fixed_income_securities.txt (636), Options, Futures and Other Derivatives 8th John Hull.pdf (561), Options Futures and Other Derivatives by John C Hull.PDF (547) |
**Primary Drivers Not Reported (0/omitted):** `gamma_convexity`, `margin_collateral`, `roll_down`, `theta_time_decay`, `vol_vega`

### Position Verification: `POS-US-TERMLOAN` (Senior Secured Term Loan B)
- **Asset Class:** `loans` | **Jurisdiction:** `US` | **Currency:** `USD` | **As Of:** `2026-12-22`
- **Reference Rate:** `SOFR` (RFR, day count `ACT/360`, jurisdiction `US`)
- **Observed ΔMV (T - T-1):** `-40,000.00 USD`
- **Attributed ΔMV:** `-40,000.00 USD`
- **Unexplained Residual:** `0.00 USD` (0.00%)
- **Confidence:** **`Confirmed`**

| Driver | Amount | Formula (from KB) | Top Evidence Sources |
|---|---:|---|---|
| `credit_cs01` | -55,000.00 | `-CS01 * dSpread_bp + JTD` | fixed_income_securities.txt (427), chapter_08_spreads_101.md (271), chapter_52_credit_trading_strategies.md (271) |
| `carry_accrual` | 14,800.00 | `Accrued_t - Accrued_t_minus_1 + Coupon_Paid + Dividend - Funding_Cost` | fixed_income_securities.txt (636), Options, Futures and Other Derivatives 8th John Hull.pdf (561), Options Futures and Other Derivatives by John C Hull.PDF (547) |
| `ir_dv01` | 200.00 | `-DV01 * dY_bp  or  Rho * dr` | fixed_income_securities.txt (1052), Bruce Tuckman Fixed Income Seucrities.pdf (574), chapter_11_dv01_pv01_definitions_computation.md (390) |
**Primary Drivers Not Reported (0/omitted):** `corporate_action_lifecycle`, `fx_translation`, `margin_collateral`
