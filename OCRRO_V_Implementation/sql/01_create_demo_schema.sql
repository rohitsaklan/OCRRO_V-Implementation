BEGIN
  EXECUTE IMMEDIATE 'DROP TABLE ocrro_orders PURGE';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
BEGIN
  EXECUTE IMMEDIATE 'DROP TABLE ocrro_customers PURGE';
EXCEPTION WHEN OTHERS THEN IF SQLCODE != -942 THEN RAISE; END IF;
END;
/
CREATE TABLE ocrro_customers (
  customer_id NUMBER PRIMARY KEY,
  customer_name VARCHAR2(100) NOT NULL,
  region VARCHAR2(20) NOT NULL,
  segment VARCHAR2(20) NOT NULL
);
CREATE TABLE ocrro_orders (
  order_id NUMBER PRIMARY KEY,
  customer_id NUMBER NOT NULL REFERENCES ocrro_customers(customer_id),
  order_date DATE NOT NULL,
  status VARCHAR2(12) NOT NULL,
  amount NUMBER(12,2) NOT NULL
);
CREATE INDEX idx_ocrro_orders_date ON ocrro_orders(order_date);
CREATE INDEX idx_ocrro_orders_customer ON ocrro_orders(customer_id);
CREATE INDEX idx_ocrro_customers_region ON ocrro_customers(region);
