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

## State borders: `src/rainmap/data/boundaries/br_uf.geojson`

IBGE, Malhas territoriais (API de malhas, 27 states, intermediate quality). Source: <https://servicodados.ibge.gov.br/api/v3/malhas>.

## Forecast

NOAA/NCEP Global Forecast System (GFS), 0.25 degree, read from the AWS Open Data bucket `noaa-gfs-bdp-pds`.
Data from the US government. This project is not endorsed by NOAA.
