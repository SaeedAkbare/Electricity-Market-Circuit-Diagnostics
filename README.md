# Electricity Market Circuit Diagnostics

An exploratory, reproducible evaluation of circuit-inspired price dynamics using Spanish-connected intraday electricity transactions. **Market-state conditioning helps modestly; a second-order advantage is not established.** This is not a trading strategy or a validated market-instability detector.

Read the [complete mathematical formulation](MATHEMATICAL_FORMULATION.md): feature construction, first- and second-order equations, state-space solution, illustrative RLC derivation, estimation objectives, chronological splits, prediction intervals and evaluation metrics.

## Research question and hypothesis

Can second-order dynamics improve 30-minute price-response predictions beyond equally informed first-order and unrestricted models, after conditioning on transaction activity and time to delivery?

Hypothesis: adjustment inertia and damping add predictive value. **The present comparison does not support a clear incremental second-order benefit.**

## Process at a glance

```mermaid
flowchart TD
 A[Public OMIE transaction archives] --> B[Parse fixed quarter-hour delivery contracts]
 B --> C[Keep timestamped trades with a disclosed Spanish side]
 C --> D[Median price by execution second]
 D --> E[Five-minute price-bin medians]
 E --> F[Past-only price deviation, velocity and material-move selection]
 C --> G[Distinct execution seconds over prior 30 minutes]
 G --> H[Activity and time-to-delivery groups]
 F --> I[Chronological model fitting]
 H --> I
 I --> J[Next-day residual calibration]
 J --> K[Following-day evaluation]
 K --> L[Error, reversal accuracy and interval coverage]
 L --> M[Compare circuit restrictions with simple benchmarks]
```

Activity is a transaction-count proxy, **not order-book liquidity**. The forecast target is a future five-minute transaction-price-bin median, not an executable quote.

## Chronological separation

```mermaid
flowchart LR
 A[Days D minus 7 to D minus 2: fit] --> B[Day D minus 1: calibrate intervals]
 B --> C[Day D: evaluate material moves]
 C --> D[Advance one day and repeat]
```

Every training target ends before calibration begins; every calibration target ends before evaluation begins. Features use observations strictly before their origin. The activity split uses the training median; the delivery split is fixed at three hours. Each regime needs 200 fitting origins, otherwise the global fit is used. No fallback was needed in the reported run.

## Model interpretation

Let x be price minus a trailing rolling-median reference and v its estimated past velocity. The reference is a forecasting anchor, not an observed economic equilibrium.

| Model | Assumption |
|---|---|
| Persistence | Future price equals current price |
| First order | dx/dt = −kx |
| Second order | d²x/dt² + 2ζω dx/dt + ω²x = 0 |
| Unrestricted | Horizon-specific linear response to the same x and v |

```mermaid
flowchart LR
 X[Price deviation x] --> A[Restoring term: minus omega squared times x]
 V[Estimated velocity v] --> B[Damping term: minus 2 zeta omega times v]
 A --> S[Sum gives acceleration]
 B --> S
 S --> I[Integrate response to forecast horizon]
 I --> P[Add rolling reference to predict price]
```

This is a reduced-form oscillator analogy. R, L and C are not separately measured or identified. Positive bounded damping is imposed; these fits cannot establish whether the actual market is stable.

## Results

![Error and interval coverage](results/conditional_response_2026_12_08/results.png)

439 selected events across 26 evaluation days, August 8–September 3, 2026. Data had been inspected previously: this is **exploratory historical replay**, not independent confirmation.

| Model | Equal-day MAE, EUR/MWh | Event-weighted MAE | Coverage of nominal 80% interval |
|---|---:|---:|---:|
| Persistence | 6.790 | 7.281 | 69.2% |
| Global second order | 6.524 | 7.001 | 68.6% |
| Global unrestricted | 6.522 | 6.878 | 70.6% |
| Conditional first order | 6.405 | 6.883 | 69.7% |
| Conditional second order | 6.417 | 6.890 | 69.7% |
| Conditional unrestricted | 6.435 | 6.816 | 70.6% |

Conditional second order improves equal-day MAE by 5.5% versus persistence and 1.6% versus global second order. It does not clearly beat the conditional alternatives. Its paired difference versus conditional unrestricted is −0.018 EUR/MWh, with an exploratory three-day-block bootstrap interval of [−0.162, +0.224]. Event weighting favors unrestricted dynamics instead.

All 104 regime oscillator fits are overdamped; 102 approach parameter bounds. Nominal intervals under-cover outcomes. These findings do not establish an oscillatory mechanism, structural stability, causal effects, profitability or novelty over the literature.

## Reproduce

Python 3.12 was used. Create a virtual environment, then:

```bash
pip install -r requirements.txt
python -m unittest test_conditional_response_pilot -v
python omie_event_data.py --self-test
python omie_event_data.py
python conditional_response_pilot.py
python report_conditional_response.py
```

The ingestion step downloads August; the pilot retrieves September when needed. Downloads require network access and may be large. Raw archives are excluded from Git. Existing panel caches are reused; use a clean checkout for full reproduction. `environment-lock.txt` records the original environment; the requirements file lists direct dependencies.

To inspect the stored result without downloading raw data, install dependencies and run `python report_conditional_response.py`. This verifies saved prediction metrics and regenerates the figure and HTML report.

## Repository map

- `omie_event_data.py`: acquisition, source parsing, checksum metadata.
- `response_validation.py`: panel construction and shared model functions. Its older standalone development/test commands are outside this repository's pilot workflow.
- `conditional_response_pilot.py`: frozen choices, rolling fit/calibration/evaluation, group diagnostics.
- `test_conditional_response_pilot.py`: feature-timing and threshold tests.
- `report_conditional_response.py`: independent metric checks and presentation.
- `results/conditional_response_2026_12_08/`: protocol, summary, parameters, predictions, group metrics, figures and HTML report. Directory date preserves the original run; reviewed December 13.

## Limits and next research steps

The inherited selection requires actual outcomes at 15, 30 and 60 minutes, even though the primary horizon is 30 minutes. Calibration uses all eligible origins while evaluation selects large moves, which can affect coverage. Source timestamps remain naive; no cross-source timezone alignment is asserted. Only 26 evaluation days and multiple exploratory comparisons limit inference. No bid/ask spread, execution, fees or trading profit is evaluated.

Next: freeze a simpler conditional benchmark, test on an untouched later archive, calibrate intervals for the selected event population, and independently measure forecast/news timing before making causal or circuit-mechanism claims.

## Sources and data rights

- [OMIE public files](https://www.omie.es/es/file-access-list)
- [OMIE file schema](https://www.omie.es/sites/default/files/2025-09/formato_ficheros_inf_pub_137_1.pdf)

Raw source data is not redistributed here. Stored predictions are derived research outputs, not the complete trade archive. Source data rights remain with their providers; review their conditions before reuse. No software reuse license is granted yet.
