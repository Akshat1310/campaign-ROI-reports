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
