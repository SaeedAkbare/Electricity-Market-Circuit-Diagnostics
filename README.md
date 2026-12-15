# Electricity Market Circuit Diagnostics

An exploratory, reproducible evaluation of circuit-inspired price dynamics using Spanish-connected intraday electricity transactions. **Market-state conditioning helps modestly; a second-order advantage is not established.** This is not a trading strategy or a validated market-instability detector.

![Error and interval coverage](results/conditional_response_2026_12_08/results.png)

**Main result:** Across 439 events and 26 evaluation days, the conditional second-order model reduces equal-day forecast error by 5.5% versus persistence, but does not clearly outperform the simpler conditional alternatives. Its nominal 80% intervals cover only 69.7% of outcomes. These are exploratory results on previously inspected data.

[See detailed results and limitations](#results).

Read the [complete mathematical formulation](MATHEMATICAL_FORMULATION.md): feature construction, first- and second-order equations, state-space solution, illustrative RLC derivation, estimation objectives, chronological splits, prediction intervals and evaluation metrics.

## Research questions, hypotheses and conclusions

### Main research question

**Can a circuit-based representation give an electricity-market analyst useful, testable insight into how prices respond to disturbances—whether responses decay, persist or amplify—and under which market conditions?**

The broader ambition is to understand response mechanisms and inform decisions, not merely to assign circuit names to fitted curves. Answering it requires economically meaningful states, identifiable feedback mechanisms and independent validation.

### Question tested by this pilot

**Does a circuit-inspired second-order response improve 30-minute price predictions beyond simpler first-order and unrestricted linear response models, when all models have access to the same past observations and market-state grouping?**

The grouping uses recent transaction activity and time to delivery. The second-order and unrestricted models use the same price-deviation and velocity inputs; the first-order model uses only price deviation. Price moves are selected from past observations, not identified as exogenous shocks. This is a reduced-form predictive comparison, not a causal intervention or market-stability test.

### Hypotheses and their status

| Hypothesis | Evaluation | Verdict |
|---|---|---|
| **H1 — Incremental dynamic value:** second-order damping and inertia improve predictions beyond the conditional first-order and unrestricted benchmarks. | Primary: equal-day 30-minute MAE, with paired block-bootstrap comparisons. | **Not supported in this sample.** No clear second-order advantage over the conditional alternatives. |
| **H2 — Market-state conditioning:** fitting responses separately by activity and time to delivery improves prediction compared with a global fit. | Compare conditional and global versions within the same model family. | **Exploratory support.** Conditional second-order equal-day MAE is about 1.6% lower than global second-order MAE; this is not evidence that the gain is unique to circuit models. |
| **H3 — Useful uncertainty estimates:** nominal 80% residual intervals achieve approximately 80% coverage on selected events. | Check observed coverage on later evaluation days. | **Not achieved.** Conditional second-order coverage is 69.7%. |
| **Broader mechanism hypothesis:** economically grounded circuit elements identify real market damping, amplification and intervention effects. | Requires independently measured disturbances, states and feedback, with a design that permits testing instability. | **Not tested by this pilot.** Stable model dynamics are imposed, and economic R, L and C are not separately identified. |

These are the interpretive hypotheses used to summarize the experiment, not a claim of independent preregistration. The archive had already been inspected; all verdicts are exploratory.

### Conclusions

The chronological replay evaluates **439 selected events across 26 days**. Conditional second-order equal-day MAE is **6.417 EUR/MWh**, versus **6.790** for persistence, **6.405** for conditional first order and **6.435** for conditional unrestricted response. Its 5.5% improvement over persistence does **not** establish superiority over the stronger benchmarks. With event weighting instead of equal-day weighting, the unrestricted model ranks best.

All **104 regime oscillator fits are overdamped**, and **102 approach parameter bounds**. This weakens interpretation of fitted dynamic parameters; it neither proves real-market stability nor rules out oscillations under other conditions. The prediction intervals also understate uncertainty in the evaluated event population.

**What we can claim:** an exploratory empirical evaluation of circuit-inspired response restrictions, including their predictive, identification and calibration limitations. Conditioning on observable market state is promising; additional second-order complexity has not shown clear incremental value.

**What remains open:** the original question about causal market mechanisms, damping versus amplification, useful intervention design and practical analyst decision improvement. We do not claim a novel economic mechanism, a validated instability detector, a trading edge or established superiority over existing methods.

## Process at a glance

![Process overview: OMIE archives, observation filtering, price and activity features, chronological model fitting, calibration, evaluation and benchmark comparison](docs/process-overview.png)

**Process:** acquire transactions → select fixed delivery contracts → build past-only price and activity features → fit competing models → calibrate intervals on the following day → evaluate on the next day → compare errors and coverage.

[Open the full-size process diagram](docs/process-overview.png) · [Scalable SVG](docs/process-overview.svg). Regenerate with `python build_process_diagram.py`.

Activity is a transaction-count proxy, **not order-book liquidity**. The forecast target is a future five-minute transaction-price-bin median, not an executable quote.

## Chronological separation

```mermaid
flowchart LR
 A[Days D minus 7 to D minus 2: fit] --> B[Day D minus 1: calibrate intervals]
 B --> C[Day D: evaluate material moves]
 C --> D[Advance one day and repeat]
```

Every training target ends before calibration begins; every calibration target ends before evaluation begins. Features use observations strictly before their origin. The activity split uses the training median; the delivery split is fixed at three hours. Each regime needs 200 fitting origins, otherwise the global fit is used. No fallback was needed in the reported run.

## Circuit topologies and mathematical formulation

![RC and series-RLC voltage-response analogies](docs/circuit-topologies.svg)

**These are illustrative electrical topologies, not identified market networks.** The observed circuit output is capacitor voltage, not branch current. The empirical model fits a price deviation around a frozen rolling reference; it does not estimate an applied economic voltage source or a measured capacitor stock.

| Circuit symbol | Electrical role | Status in this market model |
|---|---|---|
| $`V_s`$ | Constant applied voltage during the response | Analogue of the frozen price reference; not an observed external shock |
| $`R`$ | Resistance; dissipates electrical energy | Contributes to an adjustment/damping coefficient; no measured economic dissipation law |
| $`L`$ | Inductance; stores magnetic energy and opposes rapid current change | Contributes to second-order dynamics; no independently measured economic inertia |
| $`C`$ | Capacitance; stores electric charge and energy | Provides a state in the analogy; not inferred from cumulative trades or physical storage |
| $`V_C`$ | Capacitor voltage, the output | Formal analogue of price; no literal electrical units implied |

### 1. Market features

For a fixed delivery contract, let $`\tilde{p}_t`$ be the past five-minute price series, $`\Delta=1/12`$ hour, and $`m_t`$ the median of twelve trailing values. Then

```math
m_t=\mathrm{median}_{j=0,\ldots,11}\tilde{p}_{t-j\Delta},
\qquad x_t=\tilde{p}_t-m_t,
\qquad v_t=\frac{\tilde{p}_t-\tilde{p}_{t-2\Delta}}{2\Delta}.
```

Each observed price bin is a median of execution-second medians from times strictly before its label. Past gaps may be forward-filled for at most two bins; future targets are never filled. The reference stays fixed during each forecast. Velocity is a backward price estimate used as the model's initial state, not an independently observed economic variable.

### 2. RC topology: first-order relaxation

Kirchhoff's voltage equation and the capacitor relation yield

```math
V_s=Ri+V_C,\qquad i=C\dot V_C
\quad\Longrightarrow\quad RC\dot V_C+V_C=V_s.
```

For constant $`V_s`$, let $`x=V_C-V_s`$. The homogeneous response and empirical forecast are

```math
\dot x=-kx,\qquad k=\frac{1}{RC},\qquad
\widehat{p}_{t+h}^{(1)}=m_t+x_t e^{-kh}.
```

The fit estimates $`k`$, not $`R`$ and $`C`$ separately. A rising capacitor-voltage response to a step is distinct from the decaying branch-current response of the same RC circuit.

### 3. Series-RLC topology: second-order response

For the second illustrated topology,

```math
V_s=Ri+L\dot i+V_C,\qquad i=C\dot V_C
\quad\Longrightarrow\quad LC\ddot V_C+RC\dot V_C+V_C=V_s.
```

With constant source and $`x=V_C-V_s`$:

```math
\ddot x+2\zeta\omega\dot x+\omega^2x=0,
\qquad \omega^2=\frac{1}{LC},\qquad 2\zeta\omega=\frac{R}{L}.
```

Here $`\omega`$ is a natural-frequency parameter in inverse hours and $`\zeta`$ is dimensionless damping. In the fitted market response,

```math
A=\begin{bmatrix}0&1\\-\omega^2&-2\zeta\omega\end{bmatrix},
\qquad
\widehat{p}_{t+h}^{(2)}=m_t+\begin{bmatrix}1&0\end{bmatrix}e^{Ah}
\begin{bmatrix}x_t\\v_t\end{bmatrix}.
```

Its poles are

```math
\lambda_\pm=-\zeta\omega\pm\omega\sqrt{\zeta^2-1}.
```

| Damping ratio | Mathematical response |
|---|---|
| $`0<\zeta<1`$ | Underdamped, complex poles |
| $`\zeta=1`$ | Critically damped, repeated negative pole |
| $`\zeta>1`$ | Overdamped, two negative real poles |

Overdamping excludes sinusoidal natural modes, but does not guarantee monotonicity for every initial velocity. The implemented positive bounds impose stable model poles. They do **not** prove that the actual market is stable.

Only the combinations $`LC`$ and $`R/L`$ correspond to the fitted parameters. Any positive choice of $`L`$, with $`C=1/(L\omega^2)`$ and $`R=2\zeta\omega L`$, gives the same equation. No unique economic $`(R,L,C)`$ is identified. No RL or parallel-RLC topology was fitted in this pilot.

### 4. Benchmarks and estimation

The persistence and unrestricted benchmarks are

```math
\widehat{p}_{t+h}^{\mathrm{persist}}=\tilde{p}_t,
\qquad
\widehat{p}_{t+h}^{\mathrm{free}}=\tilde{p}_t+\beta_{x,h}x_t+\beta_{v,h}v_t.
```

The unrestricted model uses the same $`x_t,v_t`$ inputs as second order, with independent coefficients at each horizon. The second-order restriction ties all horizons to one pair $`(\zeta,\omega)`$.

All fitted models minimize multi-horizon squared errors over $`\mathcal H=\{0.25,0.5,1\}`$ hours:

```math
\widehat\theta=\arg\min_\theta\sum_{i\in\mathcal T}\sum_{h\in\mathcal H}
\left(\widehat{p}_{i,h}(\theta)-y_{i,h}\right)^2.
```

The implementation divides residuals by one training-set scale, which does not change this minimizer. Bounds are $`0.001\le k\le60`$, $`0.02\le\zeta\le20`$ and $`0.05\le\omega\le60`$, with time measured in hours. Conditional models fit separately by training-median activity and the fixed three-hour time-to-delivery split.

### 5. Evaluation and uncertainty

The primary metric averages absolute errors within each evaluation day, then weights days equally:

```math
\mathrm{MAE}_{\mathrm{day}}=\frac1{n_D}\sum_D\frac1{N_D}\sum_{i\in\mathcal E_D}
\left|\widehat{p}_{i,0.5}-y_{i,0.5}\right|.
```

For each model, residuals on the preceding calibration day are $`r_i=y_{i,0.5}-\widehat{p}_{i,0.5}`$. Nominal 80% intervals are

```math
I_{i,0.8}=\left[\widehat{p}_{i,0.5}+Q_{0.1}(r),\;
\widehat{p}_{i,0.5}+Q_{0.9}(r)\right].
```

Residual quantiles are pooled across groups for each conditional model; nominal coverage is not guaranteed. Paired model comparisons use a three-retained-day moving-block bootstrap. See the [complete mathematical formulation](MATHEMATICAL_FORMULATION.md) for event thresholds, exact time partitions, reversal classification, calibration details and equation-to-code mapping.

### Dynamic interpretation diagram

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
