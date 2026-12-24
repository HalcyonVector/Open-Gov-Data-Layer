---
pretty_name: Open Gov Data Layer
license: other
license_name: per-source
license_link: https://github.com/HalcyonVector/Open-Gov-Data-Layer#data-source
language:
- en
tags:
- product-recalls
- government
- open-data
configs:
- config_name: recalls
  data_files: tables/*/recalls/*.parquet
---

# Open Gov Data Layer

Product recalls and safety alerts from the United States, Canada, the European Union, the United Kingdom, France and India, with every version of every record that was seen. Updated daily.

Each row is a record that was added, changed or removed by one fetch, so a record with edits has several rows. The [code and documentation](https://github.com/HalcyonVector/Open-Gov-Data-Layer) explain how to turn these into the current table or the table as of a past date.

- `tables/`: change files in Parquet
- `raw/`: the exact bytes received, compressed
- `manifest.parquet`: one row per fetch, including failures

## Sources and licences

- US Consumer Product Safety Commission: US public domain
- Government of Canada: contains information licensed under the [Open Government Licence - Canada](https://open.canada.ca/en/open-government-licence-canada)
- EU Safety Gate, European Commission: CC0
- UK Office for Product Safety and Standards: contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)
- UK Food Standards Agency: contains public sector information licensed under the same Open Government Licence v3.0
- US Food and Drug Administration, through [openFDA](https://open.fda.gov/license/): CC0
- France, DGCCRF: [RappelConso](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-trie/), under the [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/), last updated on the date of each fetch
- Bureau of Indian Standards: source of the Indian recalls, taken from its [product recall page](https://www.bis.gov.in/public-alert-for-product-recall-on-account-of-non-conformity-of-product/?lang=en) and reproduced under its [copyright policy](https://www.bis.gov.in/copyright-policy/?lang=en)

This is a student project, not affiliated with any government agency. Check the regulator's own site before deciding whether a product is safe.
