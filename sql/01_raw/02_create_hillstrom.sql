-- Raw layer: exact copy of the Hillstrom MineThatData e-mail experiment (64,000 customers).
-- The file has no customer id, so customer_key numbers the rows in file order.

CREATE SCHEMA IF NOT EXISTS raw;

DROP TABLE IF EXISTS raw.hillstrom;
CREATE TABLE raw.hillstrom (
    customer_key INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recency INTEGER,
    history_segment TEXT,
    history NUMERIC(10, 2),
    mens SMALLINT,
    womens SMALLINT,
    zip_code TEXT,
    newbie SMALLINT,
    channel TEXT,
    segment TEXT,
    visit SMALLINT,
    conversion SMALLINT,
    spend NUMERIC(10, 2)
);
