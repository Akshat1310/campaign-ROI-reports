-- One row of fixed figures the profit measures need.

CREATE OR REPLACE VIEW report.v_pbi_model_constants AS
SELECT
    MAX(value) FILTER (WHERE name = 'list_size_estimated') AS list_size_estimated,
    MAX(value) FILTER (WHERE name = 'mean_receipt_value_all') AS mean_receipt_value,
    MAX(value) FILTER (WHERE name = 'gross_margin_base') AS gross_margin_base,
    MAX(value) FILTER (WHERE name = 'sms_cost_base') AS sms_cost_base,
    MAX(value) FILTER (WHERE name = 'n_boot') AS n_boot
FROM report.model_constants;
