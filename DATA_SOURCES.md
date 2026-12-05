# Data sources and credits

## Crop mask: `src/rainmap/data/masks/soy.tif`

Made with `tools/build_mask_spam.py` from the IFPRI SPAM 2020 harvested-area table (soybean, column `SOYB_A`, Brazil,
average of 2019-2021). Each cell is 5 arc-minutes (about 9 km). The value is the percent of the cell harvested with soybean.
The file is an adaptation of the source data. The author of this repository made the adaptation. IFPRI did not.

**Please cite (IFPRI asks users to cite it as the source of the data):**

> International Food Policy Research Institute (IFPRI), 2026, "Global Spatially-Disaggregated Crop Production Statistics Data for 2020 Version 2.0 Release 2", https://doi.org/10.7910/DVN/SWPENT, Harvard Dataverse, V6

Terms: IFPRI Dataverse Terms of Use. The terms ask that publications that use the data cite IFPRI as the source,
and that nobody suggests IFPRI endorses a product built on the data. This project is not endorsed by IFPRI.
Check the terms on the dataset page if you reuse the mask: <https://doi.org/10.7910/DVN/SWPENT>.

Version note: the table used here was checked to match the SPAM 2020 layout (harvested area, 2019-2021 average).
The exact release (V1 or V2) of the file was not verified.

## Observed normal (optional, `--normal obs`): `src/rainmap/data/normals/merge_daily_0p25_2001-2025.npz`

Made with `tools/build_obs_normal.py` from the MERGE daily precipitation analysis of CPTEC/INPE (gauges and satellite, 0.1 degree),
public FTP: <https://ftp.cptec.inpe.br/modelos/tempo/MERGE/GPM/DAILY/>. The file holds the mean daily rain per calendar day
over 2001-2025, binned to 0.25 degree and smoothed over plus and minus 7 days. It is an adaptation made by the author of this repository.

**Please cite:**

> Rozante, J. R., Moreira, D. S., Goncalves, L. G. G., Vila, D. A. (2010). Combining TRMM and surface observations of precipitation: technique and validation over South America. Weather and Forecasting, 25(3), 885-894. https://doi.org/10.1175/2010WAF2222325.1

Data: CPTEC/INPE (MERGE). The repository owner confirmed with INPE that this use and redistribution are allowed (2026-12-05).
The written terms were not found online. The confirmation is not in this repository. You can rebuild the file with the tool (about 30 minutes).

## State borders: `src/rainmap/data/boundaries/br_uf.geojson`

IBGE, Malhas territoriais (API de malhas, 27 states, intermediate quality). Source: <https://servicodados.ibge.gov.br/api/v3/malhas>.

## Forecast

NOAA/NCEP Global Forecast System (GFS), 0.25 degree, read from the AWS Open Data bucket `noaa-gfs-bdp-pds`.
Data from the US government. This project is not endorsed by NOAA.
