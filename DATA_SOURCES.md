# Data sources and attribution

This application uses seven unmodified CSVs from **Ajay Kumar and Utkarsh Khaire (2026), _A Synthetic SAP-Structured FP&A Dataset with Plan Versions_, v1.1.2**. The cited release is dated 11 September 2026. A SHA-256 comparison of all 33 non-hidden files in the local data tree matched the archive at tag `v1.1.2`, commit `a0a778ca31701b97295071fd1289e4e73f59ebc2`. [Pinned source tree](https://github.com/sapajaykumar/sap-fpa-dataset/tree/a0a778ca31701b97295071fd1289e4e73f59ebc2) · [Citation metadata](https://github.com/sapajaykumar/sap-fpa-dataset/blob/a0a778ca31701b97295071fd1289e4e73f59ebc2/CITATION.cff) · [Datasheet](https://github.com/sapajaykumar/sap-fpa-dataset/blob/a0a778ca31701b97295071fd1289e4e73f59ebc2/DATASHEET.md)

Zenodo's record metadata confirms both authors, the CC BY 4.0 license, version DOI `10.5281/zenodo.22703035`, and all-versions DOI `10.5281/zenodo.21888240`. It links to the same GitHub tag. [Version DOI](https://doi.org/10.5281/zenodo.22703035) · [All-versions DOI](https://doi.org/10.5281/zenodo.21888240) · [Zenodo record metadata](https://zenodo.org/api/records/22703035)

| Material | Use in this project |
| --- | --- |
| `acdoca_universal_journal.csv` | Primary actuals with 159,934 rows covering FY2022–2025 |
| `plan_versions.csv` | 22,656 rows across Budget and Rolling Forecast |
| `dim_company_code.csv`, `dim_cost_center.csv`, `dim_cost_center_group.csv`, `dim_gl_account.csv`, `dim_profit_center.csv` | Company and accounting dimensions |
| `acdoca_actuals.csv` | Equivalent classic FI schema, retained locally for audit and Git-ignored |
| `aggregate_revenue_results.csv`, `reference_outputs/` | External research artifacts retained locally and Git-ignored. Use the source release to access them. |
| Upstream `src/` | MIT-licensed upstream generator and analysis code. This application uses its published CSVs and includes no upstream source-code files. |

## License and redistribution

The upstream notice licenses the source dataset under CC BY 4.0. Preserve the authors' attribution, the source link and [LICENSE-DATA](LICENSE-DATA), link the license, and indicate any changes when sharing. The seven bundled input CSVs are unmodified. Reporting transformations, forecast results and scenarios are calculated independently by this application. The upstream MIT source-code notice is separate from the data notice and does not determine the license for this application's code. [Pinned data notice](https://github.com/sapajaykumar/sap-fpa-dataset/blob/a0a778ca31701b97295071fd1289e4e73f59ebc2/LICENSE-DATA) · [CC BY 4.0 legal code](https://creativecommons.org/licenses/by/4.0/legalcode) · [Upstream MIT license](https://github.com/sapajaykumar/sap-fpa-dataset/blob/a0a778ca31701b97295071fd1289e4e73f59ebc2/LICENSE)

The pinned data notice applies to dataset files in `data/`. It does not separately identify terms for individual paper figures or reference artifacts. This release candidate excludes the entire reference bundle and the aggregate benchmark CSV. Confirm artifact-specific coverage before republishing any of them.

## Scope of use

The data is synthetic and contains no real SAP customer or employer records. The verified source files carry EUR, USD and INR by company. These currencies remain separate. The supplied Rolling Forecast has no vintage or issue timestamp in the flat CSV and serves as a historical planning comparator.
