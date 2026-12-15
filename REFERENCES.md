# Academic references

Selected context for the pilot, not a systematic literature review or a claim of novelty. The implemented equations and evaluation are documented in [Mathematical formulation](MATHEMATICAL_FORMULATION.md).

1. **Hutters, C., & Mendel, M. B. (2024).** Economic Circuit Theory: Electrical Network Theory for Dynamical Economic Systems. *IEEE Access, 12*, 172696–172713. [DOI](https://doi.org/10.1109/ACCESS.2024.3465228) · [Author manuscript](https://research.tudelft.nl/files/232222218/Economic_Circuit_Theory_Electrical_Network_Theory_for_Dynamical_Economic_Systems.pdf).

   Develops an agent-based economic circuit framework using behavioral and constitutive laws. It establishes prior art for the broad analogy. This repository instead fits reduced-form price responses; the illustrative RC/RLC diagrams are not a replication or empirical validation of that structural framework.

2. **Uniejewski, B., Marcjasz, G., & Weron, R. (2019).** Understanding intraday electricity markets: Variable selection and very short-term price forecasting using LASSO. *International Journal of Forecasting, 35*(4), 1533–1547. [DOI](https://doi.org/10.1016/j.ijforecast.2019.02.001) · [Publisher](https://www.sciencedirect.com/science/article/pii/S0169207019300123).

   Studies very short-term intraday forecasting and variable selection using German EPEX data. It motivates a stronger intraday benchmark family for future evaluation. This pilot's unrestricted two-feature regression is not LASSO, and its results do not demonstrate superiority over this paper's methods.

3. **Lago, J., Marcjasz, G., De Schutter, B., & Weron, R. (2021).** Forecasting day-ahead electricity prices: A review of state-of-the-art algorithms, best practices and an open-access benchmark. *Applied Energy, 293*, 116983. [DOI](https://doi.org/10.1016/j.apenergy.2021.116983) · [Institutional record](https://research.tudelft.nl/en/publications/forecasting-day-ahead-electricity-prices-a-review-of-state-of-the/).

   Provides forecasting benchmarks and guidance for evaluating new predictive methods. Relevant to comparative evaluation and reproducibility; its day-ahead results are not directly comparable with this pilot's intraday event sample. The benchmark models are not implemented here.

4. **Gneiting, T., Balabdaoui, F., & Raftery, A. E. (2007).** Probabilistic forecasts, calibration and sharpness. *Journal of the Royal Statistical Society: Series B (Statistical Methodology), 69*(2), 243–268. [DOI](https://doi.org/10.1111/j.1467-9868.2007.00587.x) · [Publisher](https://academic.oup.com/jrsssb/article/69/2/243/7109375).

   Distinguishes calibration from concentration of predictive distributions. This supports evaluating uncertainty separately from point accuracy. The repository checks empirical interval coverage; it does not implement a full probabilistic forecast evaluation or obtain guaranteed coverage from its residual quantiles.

## Scope of the contribution

The pilot contributes an exploratory comparison of response restrictions and documents parameter and uncertainty limitations on a particular sample. A broader contribution would require an untouched evaluation sample, stronger intraday benchmarks, and independently measured economic states before interpreting fitted parameters as mechanisms. These references do not establish that the comparison itself is novel.
