# Electricity Market Circuit Diagnostics

An exploratory, reproducible evaluation of circuit-inspired price dynamics using Spanish-connected intraday electricity transactions. **Market-state conditioning helps modestly; a second-order advantage is not established.** This is not a trading strategy or a validated market-instability detector.

![Error and interval coverage](results/conditional_response_2026_12_08/results.png)

**Main result:** Across 439 events and 26 evaluation days, the conditional second-order model reduces equal-day forecast error by 5.5% versus persistence, but does not clearly outperform the simpler conditional alternatives. Its nominal 80% intervals cover only 69.7% of outcomes. These are exploratory results on previously inspected data.

[See detailed results and limitations](#results).

## Research question and verdict

**Does a circuit-inspired second-order response improve 30-minute price predictions beyond first-order and unrestricted linear models, after conditioning on transaction activity and time to delivery?**

| Hypothesis | Pilot verdict |
|---|---|
| Second-order dynamics add value beyond conditional benchmarks. | **Not supported in this sample.** |
| Conditioning on market state improves a global response model. | **Exploratory support:** 1.6% lower equal-day MAE for conditional versus global second order. |
| Nominal 80% intervals provide approximately 80% event coverage. | **Not achieved:** 69.7% coverage for conditional second order. |

These hypotheses summarize an exploratory replay, not an independently preregistered test. The broader question—whether economically grounded circuits explain damping, amplification and intervention effects—remains untested.

## Results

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

All 104 regime oscillator fits are overdamped; 102 approach parameter bounds. Nominal intervals under-cover outcomes. [Saved metrics and prediction-level outputs](results/conditional_response_2026_12_08/).

## Process at a glance

![Process overview: OMIE archives, observation filtering, price and activity features, chronological model fitting, calibration, evaluation and benchmark comparison](docs/process-overview.png)

Fit on six days, calibrate intervals on the following day, and evaluate selected price moves on the next day; advance and repeat. Targets finish before the next partition begins. Conditional fits split by training-median activity and three hours to delivery.

Activity is a transaction-count proxy, **not order-book liquidity**. The forecast target is a future five-minute transaction-price-bin median, not an executable quote.

## Circuit topologies and core equations

![RC and series-RLC voltage-response analogies](docs/circuit-topologies.svg)

These are **illustrative electrical analogies** with capacitor voltage as output. Let $`x_t=\tilde{p}_t-m_t`$, where $`m_t`$ is a trailing one-hour median, held fixed during each forecast. Initial velocity uses the backward ten-minute price change per hour.

The first-order RC and second-order series-RLC responses are:

```math
\dot x=-kx,\qquad k=\frac{1}{RC},
\qquad
\ddot x+2\zeta\omega\dot x+\omega^2x=0,
\quad \omega^2=\frac{1}{LC},\quad 2\zeta\omega=\frac{R}{L}.
```

The second-order forecast uses the matrix exponential:

```math
A=\begin{bmatrix}0&1\\-\omega^2&-2\zeta\omega\end{bmatrix},
\qquad \widehat{p}_{t+h}=m_t+\begin{bmatrix}1&0\end{bmatrix}e^{Ah}
\begin{bmatrix}x_t\\v_t\end{bmatrix}.
```

Resistance represents dissipation, inductance inertia and capacitance storage **in the electrical circuit**; corresponding economic laws are not measured here. Only parameter combinations are fitted, not unique economic R, L and C. Positive parameter bounds impose stable model poles and cannot establish real-market stability.

[Complete mathematical formulation](MATHEMATICAL_FORMULATION.md): feature definitions, circuit derivation, poles, benchmarks, fitting bounds, intervals, metrics and equation-to-code mapping.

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

The ingestion step downloads August; the pilot retrieves September when needed. Downloads require network access and may be large. Raw archives are excluded from Git. Existing panel caches are reused; use a clean checkout for full reproduction. Upstream archive changes can affect a rerun. `requirements.txt` lists seven direct dependencies. For the pinned runtime snapshot, install with `pip install -r environment-lock.txt` instead; it includes their transitive dependencies for the reviewed Windows/Python 3.12 environment, not a cross-platform, hash-locked environment.

To inspect the stored result without downloading raw data, install dependencies and run `python report_conditional_response.py`. This verifies saved prediction metrics and regenerates the figure and HTML report.

## Academic context

- [Hutters & Mendel (2024)](https://doi.org/10.1109/ACCESS.2024.3465228), *IEEE Access*: prior economic circuit theory; this pilot does not identify its structural economic components.
- [Uniejewski, Marcjasz & Weron (2019)](https://doi.org/10.1016/j.ijforecast.2019.02.001), *International Journal of Forecasting*: intraday LASSO forecasting, a benchmark family not implemented here.
- [Lago et al. (2021)](https://doi.org/10.1016/j.apenergy.2021.116983), *Applied Energy*: forecasting benchmarks and evaluation practices; its empirical scope is day-ahead markets.
- [Gneiting, Balabdaoui & Raftery (2007)](https://doi.org/10.1111/j.1467-9868.2007.00587.x), *JRSS Series B*: calibration and sharpness of probabilistic forecasts.

[Full references and their relevance](REFERENCES.md). These sources provide context, not evidence that this pilot is novel or outperforms established methods.

## Limits and next research steps

The inherited selection requires actual outcomes at 15, 30 and 60 minutes, even though the primary horizon is 30 minutes. Calibration uses all eligible origins while evaluation selects large moves, which can affect coverage. Source timestamps remain naive; no cross-source timezone alignment is asserted. Only 26 evaluation days and multiple exploratory comparisons limit inference. No bid/ask spread, execution, fees or trading profit is evaluated.

Next: freeze a simpler conditional benchmark, test on an untouched later archive, calibrate intervals for the selected event population, and independently measure forecast/news timing before making causal or circuit-mechanism claims.

## Sources and data rights

- [OMIE public files](https://www.omie.es/es/file-access-list)
- [OMIE file schema](https://www.omie.es/sites/default/files/2025-09/formato_ficheros_inf_pub_137_1.pdf)

Raw source data is not redistributed here. Stored predictions are derived research outputs, not the complete trade archive. Source data rights remain with their providers; review their conditions before reuse. No software reuse license is granted yet.
