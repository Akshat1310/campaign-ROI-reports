# Data snapshot

Raw files live in `data/raw/` and are not committed. This file records exactly what was used. Re-download from the URLs below and check the SHA-256 to reproduce.

## X5 RetailHero (core dataset)

Source: Hugging Face mirror `dllllb/retailhero-uplift` of the X5 Retail Group RetailHero hackathon data (https://ods.ai/competitions/x5-retailhero-uplift-modeling). Downloaded 2026-12-05. SHA-256 values match those published by Hugging Face.

| File | Data rows | Size (bytes) | SHA-256 | URL |
|---|---:|---:|---|---|
| `clients.csv.gz` | 400,162 | 7,634,884 | `b8985170e03dc65fa532fb6b8ca6dd70ea5c30c35ea7c1019ee6ea2034d04099` | https://huggingface.co/datasets/dllllb/retailhero-uplift/resolve/main/data/clients.csv.gz |
| `products.csv.gz` | 43,038 | 1,054,470 | `6b72e025ff77974940ebdba63998a4349ae290a33efeb41f29989fdea6e96573` | https://huggingface.co/datasets/dllllb/retailhero-uplift/resolve/main/data/products.csv.gz |
| `purchases.csv.gz` | 45,786,568 | 608,830,890 | `1342e14e1aa9d39dc242f1b66c903f0576fd184af9dc5a3bbe932607dc2d8aba` | https://huggingface.co/datasets/dllllb/retailhero-uplift/resolve/main/data/purchases.csv.gz |
| `uplift_train.csv.gz` | 200,039 | 1,182,429 | `23aced68634c605acb93a7ab450aabac1a0ce0c8104e59ffed9941109ddc4ccd` | https://huggingface.co/datasets/dllllb/retailhero-uplift/resolve/main/data/uplift_train.csv.gz |
| `uplift_test.csv.gz` | 200,123 | 1,074,829 | `8b98fe6ee94478253f40e7ed7ebbbefeb47c78ab37fd41111f3b35b8b69373e0` | https://huggingface.co/datasets/dllllb/retailhero-uplift/resolve/main/data/uplift_test.csv.gz |
| `uplift_sample_submission.csv.gz` | 200,123 | 3,179,230 | `7dabb06e80f94e00137d694231ee4de1c03994176367d711cb8e7bbb3253a877` | https://huggingface.co/datasets/dllllb/retailhero-uplift/resolve/main/data/uplift_sample_submission.csv.gz |

## Hillstrom MineThatData e-mail experiment (replication, Phase 4b)

Source: Kevin Hillstrom, MineThatData E-Mail Analytics and Data Mining Challenge (https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html). Downloaded 2026-12-08: the author's original CSV and the scikit-uplift copy used by `sklift.datasets.fetch_hillstrom` (MD5 `a68a81291f53a14f4e29002629803ba3`, as published in scikit-uplift 0.6.0). The two files hold identical rows (checked value by value); the original is loaded. SHA-256 values were computed at download.

| File | Data rows | Size (bytes) | SHA-256 | URL |
|---|---:|---:|---|---|
| `minethatdata_original.csv` | 64,000 | 3,964,977 | `0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece` | http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv |
| `hillstorm_no_indices.csv.gz` | 64,000 | 443,070 | `bab6578f60db5d792f1c2372c502f029152a5249cf5ea84390f3b7f885d7234f` | https://github.com/maks-sh/scikit-uplift-data/releases/download/hillstrom-v1/hillstorm_no_indices.csv.gz |
