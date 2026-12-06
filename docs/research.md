# Research notes: identifying room thermal dynamics (6 Dec 2026)

Main source read in full: IEA EBC Annex 58 ST3b statistical guidelines (Madsen, Bacher et al. 2015)
https://w.iea-ebc.org/Data/publications/EBC_Annex_58_Final_Report_ST3b.pdf

- Our momentum-term model = ARX(2), the Annex 58 §4.2 method (OLS). Hourly data suits order 2; literature finds no gain beyond order 3.
- Time constants from poles: tau_i = -dt/ln(p_i). Equilibrium from steady-state gains omega(1)/phi(1).
- Selection: start simple, extend while residuals are autocorrelated or correlate with an unused input; LR/F-test (p<0.05) + BIC; drop an input only if all its lags are insignificant; flag parameter correlations > 0.98.
- Data: slow tau of 50-100 h needs data spanning several times tau: 14 days minimum, aim 21-28 days rolling.
- Identifiability: a thermostat holding T_i hides the slow mode (likely cause of 456 h for the floor-heated room). Adjacent zone: add (T_neighbour - T_i) as an input.
- Unmeasured inputs (stove): mask burning hours + ~6 h after, OR model as input; masking is the safer standard. Compare both by backtest.
- OLS bias with quantized/noisy sensors: one instrumental-variable pass (lagged inputs as instruments), then output-error refinement: 20-50 Levenberg-Marquardt iterations on free-run error over 24-48 h windows, 5-8 parameters. Kalman ML optional later (Rouchier 2018: stochastic models more consistent).
- Uncertainty: empirical per-horizon error (RMSE or quantiles) from rolling-origin free runs on held-out last 7 days; fallback sqrt(h) scaling.
- Validation: residual ACF (<=10% lags outside +-1.96/sqrt(N), explicit 24 h lag check = solar error), cross-correlation with unused inputs, free-run RMSE 24/48 h held out, t-stats.
- Solar: Kasten-Czeplak cloud factor; per-room aperture; a 24 h residual peak -> add time-of-day solar term (solar x sin/cos of hour).
- Quality grade: A white residuals and 24 h RMSE < 0.5 K; B < 1 K; C otherwise or tau at bound or rel. SE > 50% -> hide tau/equilibrium.

Sources: Bacher & Madsen 2011 doi:10.1016/j.enbuild.2011.02.005; Madsen & Holst 1995 Energy & Buildings 22:67-79;
Rouchier, Rabouille & Oberle 2018 (https://srouchier.github.io/publication/2018-bae-sde); Juricic et al. 2018
(https://core.ac.uk/download/275800191.pdf); Hollick, Gori & Elwell 2020 (https://discovery.ucl.ac.uk/10087850/1/1-s2.0-S0378778819314999-main.pdf);
Kasten & Czeplak 1980 Solar Energy 24; EN ISO 52016-1 (replaces ISO 13790 5R1C, a design method, not for identification).
