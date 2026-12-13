# Mathematical formulation

This document describes the **implemented conditional Spanish intraday pilot**. Equations below distinguish measured quantities, forecasting assumptions and circuit analogies. They do not establish an economic conservation law or identify physical circuit components.

## 1. Notation and observation clock

| Symbol | Definition | Units |
|---|---|---|
| $`c`$ | Fixed quarter-hour delivery contract | — |
| $`T_c`$ | Delivery start | Source timestamp |
| $`t`$ | Forecast origin on a five-minute grid | Source timestamp |
| $`\Delta`$ | Grid interval, $`1/12`$ hour | hours |
| $`p_{c,t}`$ | Observed bin median | EUR/MWh |
| $`\tilde{p}_{c,t}`$ | Past price, with bounded forward filling | EUR/MWh |
| $`m_{c,t}`$ | Trailing reference | EUR/MWh |
| $`x_{c,t}`$ | Price deviation from reference | EUR/MWh |
| $`v_{c,t}`$ | Backward price velocity estimate | (EUR/MWh)/hour |
| $`a_{c,t}`$ | Distinct execution seconds in preceding 30 minutes | count |
| $`\tau_{c,t}`$ | Time to delivery | hours |
| $`h`$ | Forecast horizon | hours |
| $`k,\omega`$ | Adjustment rate and natural-frequency parameter | hour$`^{-1}`$ |
| $`\zeta`$ | Damping ratio | dimensionless |

Source timestamps are used as supplied. Cross-source timezone alignment and daylight-saving interpretation have not been established. All time derivatives below use **hours**, not seconds.

Only timestamped pre-delivery transactions for 15-minute products with a disclosed Spanish buyer or seller side enter this panel. That is a selection of Spanish-connected transactions, not a reconstruction of every Spanish trading opportunity.

For prices $`P_{c,s,j}`$ recorded at execution second $`s`$, first compute

```math
q_{c,s}=\mathrm{median}_j P_{c,s,j}.
```

Then form the five-minute observation ending at $`t`$:

```math
p_{c,t}=\mathrm{median}\{q_{c,s}:t-\Delta\le s<t\}.
```

An empty bin is missing. This is a median of second-level medians, **not** a volume-weighted price. Trades exactly at $`t`$ cannot influence the feature at $`t`$.

For past features only, missing observations may be carried forward for at most two consecutive bins:

```math
\tilde{p}_{c,t}=\mathrm{ffill}_{\text{limit}=2}(p_{c,t}).
```

Future targets are never forward-filled. Contracts require at least 25 distinct execution seconds and at least 25 grid bins before entering feature construction; these are sample-availability filters, not tradable selection rules.

## 2. Features and event selection

The trailing reference and deviation are

```math
m_{c,t}=\mathrm{median}_{j=0,\ldots,11}\tilde{p}_{c,t-j\Delta},
\qquad x_{c,t}=\tilde{p}_{c,t}-m_{c,t}.
```

The velocity and 15-minute movement are

```math
v_{c,t}=\frac{\tilde{p}_{c,t}-\tilde{p}_{c,t-2\Delta}}{2\Delta},
\qquad M_{c,t}=\tilde{p}_{c,t}-\tilde{p}_{c,t-3\Delta}.
```

Thus velocity uses ten minutes of past prices. It is not a measured derivative of an economic state. In the forecast ODE, the reference is held fixed at its origin value, so this backward **price** velocity is used as the initial deviation velocity. That is a modelling convention, not the derivative of the historical rolling-reference deviation.

Let $`d_{c,t}=\tilde{p}_{c,t}-\tilde{p}_{c,t-\Delta}`$. The noise estimate is the sample standard deviation of eleven consecutive increments:

```math
\sigma_{c,t}=\sqrt{\frac{1}{10}\sum_{j=0}^{10}(d_{c,t-j\Delta}-\bar d_{c,t})^2},
\qquad
\bar d_{c,t}=\frac{1}{11}\sum_{j=0}^{10}d_{c,t-j\Delta}.
```

A candidate material move satisfies

```math
|M_{c,t}|\ge 5\ \text{EUR/MWh},\qquad |M_{c,t}|\ge2\sigma_{c,t},
```

with all required features present and twelve complete past-price grid values. Candidates are scanned chronologically within each contract; retain one only if at least one hour has elapsed since the previous retained candidate. Selection occurs **before** checking future-target availability.

Targets are

```math
y_{c,t,h}=p_{c,t+h},\qquad
\mathcal H=\{0.25,0.5,1\}\ \text{hours}.
```

The primary evaluation is $`h=0.5`$. Its target describes the five-minute bin ending 30 minutes after origin, not an instantaneous quote. The inherited panel requires observed targets at **all three horizons**, with all target-bin endpoints strictly before delivery. This availability condition can select more observable contracts and must not be interpreted as information known to a live trader.

## 3. Observable market-state groups

Define activity and time to delivery:

```math
a_{c,t}=\#\{s:t-0.5\le s<t,\ s\text{ is a distinct observed execution second for }c\},
\qquad \tau_{c,t}=T_c-t.
```

Activity counts execution seconds, not orders, volume, depth or signed flow. Multiple trades within a second contribute one activity observation.

For evaluation day $`D`$, calculate the threshold from training origins only:

```math
b_D=\mathrm{median}_{(c,t)\in\mathcal T_D}a_{c,t}.
```

The four groups are the Cartesian product

```math
g_D(c,t)=
\begin{cases}\text{near},&\tau_{c,t}\le3\\\text{far},&\tau_{c,t}>3\end{cases}
\ \times\ 
\begin{cases}\text{low activity},&a_{c,t}\le b_D\\\text{high activity},&a_{c,t}>b_D.\end{cases}
```

Models are fitted separately within each group. Fewer than 200 training origins triggers the global fallback; absent groups also retain the global prediction. No fallback was needed in the reported run. Group labels do not imply causal market regimes.

## 4. Forecasting models

Suppress $`c,t`$ temporarily, and freeze the reference $`m`$ during each forecast. Let $`u\ge0`$ denote elapsed forecast time, with $`x(0)=x`$.

### Persistence

```math
\widehat{p}^{\mathrm{persist}}(h)=\tilde{p}.
```

### First-order adjustment

```math
\dot x(u)=-kx(u),\qquad
x(h)=xe^{-kh},\qquad
\widehat{p}^{(1)}(h)=m+xe^{-kh}.
```

The fitted restriction is $`0.001\le k\le60`$ per hour. This model approaches the frozen reference monotonically. It does not use the initial velocity feature.

### Second-order response

```math
\ddot x(u)+2\zeta\omega\dot x(u)+\omega^2x(u)=0,
\qquad x(0)=x,\quad\dot x(0)=v.
```

The implementation evaluates this through a matrix exponential:

```math
z(u)=\begin{bmatrix}x(u)\\\dot x(u)\end{bmatrix},\qquad
\dot z(u)=Az(u),\qquad
A=\begin{bmatrix}0&1\\-\omega^2&-2\zeta\omega\end{bmatrix},
```

```math
\widehat{p}^{(2)}(h)=m+\begin{bmatrix}1&0\end{bmatrix}e^{Ah}\begin{bmatrix}x\\v\end{bmatrix}.
```

Bounds are $`0.02\le\zeta\le20`$ and $`0.05\le\omega\le60`$ per hour. Stable damping is therefore **imposed**, not established by the data.

The characteristic roots are

```math
\lambda_\pm=-\zeta\omega\pm\omega\sqrt{\zeta^2-1}.
```

| Parameter range | Model response class |
|---|---|
| $`0<\zeta<1`$ | Complex conjugate roots; damped sinusoidal components |
| $`\zeta=1`$ | Repeated negative root; critical damping |
| $`\zeta>1`$ | Two negative real roots; overdamping |

Overdamping rules out sinusoidal natural modes, but does **not** guarantee a monotonic price path for every initial velocity. The implemented model can have a transient turning point without oscillatory poles.

For the reported fits, all 104 regime responses have $`\zeta>1`$. Of these, 102 are near a parameter bound. This limits interpretation of the inferred rates and does not imply that actual electricity markets have stable physical poles.

### Unrestricted linear response

```math
\widehat{p}^{\mathrm{free}}(h)=\tilde{p}+\beta_{x,h}x+\beta_{v,h}v.
```

Each horizon has its own coefficients, fitted without an intercept. Units are dimensionless for $`\beta_{x,h}`$ and hours for $`\beta_{v,h}`$. It uses the same $`x,v`$ inputs as second order, but need not correspond to one common ODE across horizons. It is unrestricted relative to this response family, not a universal or nonlinear benchmark.

The second-order forecast can itself be written in this form at each horizon: if the first row of $`e^{Ah}`$ is $`(a_h,b_h)`$, then $`\beta_{x,h}=a_h-1`$ and $`\beta_{v,h}=b_h`$. Its additional restriction is that all horizons share the same two dynamic parameters.

## 5. What the circuit analogy does—and does not—mean

For an illustrative **series RLC circuit**, let $`V_C`$ be capacitor voltage, $`i`$ current and $`V_s`$ the applied voltage. Kirchhoff's voltage equation and the capacitor relation give

```math
V_s=Ri+L\dot i+V_C,\qquad i=C\dot V_C,
```

and therefore

```math
LC\ddot V_C+RC\dot V_C+V_C=V_s.
```

When $`V_s`$ is constant over a forecast, the voltage deviation $`x=V_C-V_s`$ satisfies

```math
\ddot x+\frac{R}{L}\dot x+\frac{1}{LC}x=0.
```

The formal correspondence is

```math
\omega^2=\frac{1}{LC},\qquad
2\zeta\omega=\frac{R}{L},\qquad
\zeta=\frac{R}{2}\sqrt{\frac{C}{L}}.
```

Setting $`L=0`$ in the voltage equation gives the first-order RC relaxation $`RC\dot x+x=0`$, so $`k=1/(RC)`$.

```mermaid
flowchart LR
 S[Illustrative constant voltage source] --> R[Series resistance R]
 R --> L[Series inductance L]
 L --> C[Capacitor C: observe voltage]
 C --> S
```

This diagram explains the mathematical family, **not an empirically established market topology**. The forecast matches price deviation to capacitor-voltage deviation only at the equation level. Resistance, inductance and capacitance have not been assigned separately validated economic units or measured mechanisms. No electrical current, inventory balance, energy-storage state or external voltage input is estimated here. In particular, transaction volume is not automatically current, and cumulative trading is not physical stored energy.

Even if the two dynamic parameters were well estimated, only $`R/L`$ and $`LC`$ would be identified by this correspondence. For any positive choice of $`L`$, one can set $`C=1/(L\omega^2)`$ and $`R=2\zeta\omega L`$. Thus there is no unique inferred triplet $`(R,L,C)`$.

## 6. Estimation objective and numerical restrictions

For a training set $`\mathcal T`$ and model parameters $`\theta`$, the fitting criterion is multi-horizon squared error:

```math
\widehat\theta=\arg\min_\theta
\sum_{(c,t)\in\mathcal T}\sum_{h\in\mathcal H}
\left(\frac{\widehat{p}_{c,t,h}(\theta)-y_{c,t,h}}{S_{\mathcal T}}\right)^2,
```

where $`S_{\mathcal T}=\max(\mathrm{std}_{(c,t),h}(y_{c,t,h}-m_{c,t}),1)`$, with the floor expressed in price units. It is fixed within a fit and does not change the minimizer. Rows and horizons receive equal fitting weight. The final primary metric is MAE, so the estimation loss and evaluation loss differ.

The second-order optimizer uses log parameters $`(\log\zeta,\log\omega)`$ and three starting pairs: $`(0.3,1)`$, $`(1,3)`$ and $`(4,8)`$. The lowest-cost numerical solution is retained. First order starts at $`k=1`$. These procedures do not prove global optimality. A second-order fit is reported as near a bound when its minimum distance to a bound in **log-parameter space** is less than $`0.01`$.

For the unrestricted model, let $`X`$ have rows $`(x_{c,t},v_{c,t})`$ and let $`Y`$ have columns $`y_{c,t,h}-\tilde{p}_{c,t}`$. The solution is

```math
\widehat B=X^+Y,
```

computed by least squares. The pilot compares global second-order and unrestricted models with their conditional variants, conditional first order, and persistence.

## 7. Rolling training, calibration and evaluation

For day-boundary timestamp $`D`$, among eligible panel origins define

```math
\mathcal T_D=\{(c,t):D-7\text{ days}\le t,\quad t+1\text{ hour}<D-1\text{ day}\},
```

```math
\mathcal C_D=\{(c,t):D-1\text{ day}\le t,\quad t+1\text{ hour}<D\},
```

```math
\mathcal E_D=\{(c,t):D\le t<D+1\text{ day},\quad(c,t)\text{ is a selected material event}\}.
```

The strict one-hour target guards apply even though evaluation focuses on 30 minutes. Fit and calibration use all eligible origins; evaluation uses selected material events. A day requires at least 200 fitting origins, 30 calibration origins and one evaluation event.

The loop attempts August 8 through September 3 inclusive; 26 days satisfy these conditions. Using later dates for evaluation prevents ordinary forward-looking fitting, but does not restore independence from the researcher's earlier inspection of the same archive.

## 8. Residual prediction intervals

For each model $`j`$, fit using $`\mathcal T_D`$, then obtain calibration residuals

```math
r_{i,j}=y_{i,0.5}-\widehat{p}_{i,0.5,j},\qquad i\in\mathcal C_D.
```

Let $`Q_{q,D,j}`$ be their empirical quantile, using NumPy's default linear interpolation. The nominal 80% interval for an evaluation origin is

```math
I_{i,j}=\left[\widehat{p}_{i,0.5,j}+Q_{0.1,D,j},\;
\widehat{p}_{i,0.5,j}+Q_{0.9,D,j}\right].
```

These are asymmetric additive residual bands. Calibration residuals are pooled across groups for each conditional model; intervals are **not separately calibrated within each group**. This is not a finite-sample conformal coverage guarantee. Time dependence and the difference between all-origin calibration and material-event evaluation can affect coverage.

```math
\widehat{\mathrm{coverage}}_j=\frac1N\sum_{i=1}^{N}\mathbf1\{y_{i,0.5}\in I_{i,j}\},
\qquad
\overline{\mathrm{width}}_j=\frac1N\sum_i (I^{\mathrm{upper}}_{i,j}-I^{\mathrm{lower}}_{i,j}).
```

Observed conditional second-order coverage is 69.7%, below its nominal 80%.

## 9. Error, reversal and comparative uncertainty

For model $`j`$, event-level absolute loss is $`\ell_{i,j}=|\widehat{p}_{i,0.5,j}-y_{i,0.5}|`$.

```math
\mathrm{MAE}_{\mathrm{event},j}=\frac1N\sum_i\ell_{i,j},
\qquad
\mathrm{MAE}_{\mathrm{day},j}=\frac1{n_D}\sum_D\frac1{|\mathcal E_D|}\sum_{i\in\mathcal E_D}\ell_{i,j}.
```

The primary metric weights days equally, so event-rich days do not dominate. A model's ranking may change under event weighting. Improvement against a benchmark is

```math
100\left(1-\frac{\mathrm{MAE}_{\mathrm{day},j}}{\mathrm{MAE}_{\mathrm{day},\mathrm{benchmark}}}\right)\%.
```

Reversal means retracing at least one quarter of the preceding 15-minute move:

```math
R_i=\mathbf1\left\{-\frac{y_{i,0.5}-\tilde{p}_i}{M_i}\ge0.25\right\},\qquad
\widehat R_{i,j}=\mathbf1\left\{-\frac{\widehat{p}_{i,0.5,j}-\tilde{p}_i}{M_i}\ge0.25\right\}.
```

The event rule ensures $`M_i\ne0`$. Non-reversal includes continuation, little movement and small retracements; it is not synonymous with momentum. Reported balanced accuracy is

```math
\mathrm{BA}_j=\frac12\left(\frac{\mathrm{TP}_j}{\mathrm{TP}_j+\mathrm{FN}_j}
+\frac{\mathrm{TN}_j}{\mathrm{TN}_j+\mathrm{FP}_j}\right).
```

For paired comparisons, form daily loss differences $`d_D=L_{D,\mathrm{conditional\ second}}-L_{D,j}`$. Negative differences favor conditional second order. The implemented bootstrap samples contiguous blocks of three **retained evaluation days**, with replacement, concatenates enough blocks and truncates to 26 observations. It uses 2,000 replicates and reports the 2.5th and 97.5th percentiles of mean differences. Blocks do not wrap around; missing calendar dates can create gaps within a retained-day block.

These are exploratory uncertainty intervals, not a multiple-testing-adjusted discovery claim. Few dates, reused data and remaining dependence limit interpretation.

## 10. Equation-to-code map

| Formulation | Implementation |
|---|---|
| Price aggregation, trailing features, event selection, target gate | [`make_panel`](response_validation.py) |
| Matrix exponential | [`oscillator_coefficients`](response_validation.py) |
| Parameter bounds, least squares and forecasts | [`fit` and `predict`](response_validation.py) |
| Activity count and group assignment | [`activity_panel` and `regimes`](conditional_response_pilot.py) |
| Chronological partitions, calibration, losses and bootstrap | [`run`](conditional_response_pilot.py) |
| Metric verification and results figures | [`report_conditional_response.py`](report_conditional_response.py) |

See the [README](README.md) for reproduction and the [stored protocol](results/conditional_response_2026_12_08/protocol.json) for the pilot's fixed choices. This formulation documents the executed model; it does not add a new empirical result or change the stored predictions.
