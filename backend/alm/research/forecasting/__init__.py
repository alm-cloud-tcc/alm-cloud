"""Comparative forecasting study over the assets used by the ALM platform.

The study compares a naive random-walk baseline against classical time-series
models (ARIMA, VAR), a linear regression, tree ensembles (Random Forest,
XGBoost), a multilayer perceptron and, when the runtime allows, an LSTM. The
target is the forward log return of each asset at two horizons (1 and 5 trading
days). Every stage is reproducible from a frozen data snapshot and a fixed seed.
"""
