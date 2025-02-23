CREATE TABLE sequencer (
  id NUMBER(18) PRIMARY KEY,
  counter NUMBER(18) NOT NULL
);

INSERT INTO sequencer VALUES(1,0);
CREATE TABLE users (
  id NUMBER(18) PRIMARY KEY,
  login VARCHAR2(40) UNIQUE NOT NULL,
  digest VARCHAR2(255) NOT NULL,
  display_name VARCHAR2(80) NOT NULL,
  kyc VARCHAR2(30) NOT NULL
);

CREATE TABLE sessions (
  token VARCHAR2(64) PRIMARY KEY,
  uid_ref NUMBER(18) REFERENCES users NOT NULL,
  expires NUMBER(18) NOT NULL
);

CREATE TABLE instruments (
  symbol VARCHAR2(10) PRIMARY KEY,
  company VARCHAR2(60) NOT NULL
);

CREATE TABLE markets (
  id NUMBER(18) PRIMARY KEY,
  owner_id NUMBER(18) REFERENCES users,
  step_no NUMBER(18) NOT NULL,
  dataset_hash VARCHAR2(64) NOT NULL
);

CREATE TABLE accounts (
  id NUMBER(18) PRIMARY KEY,
  uid_ref NUMBER(18) REFERENCES users,
  market NUMBER(18) REFERENCES markets NOT NULL,
  cash NUMBER(18) DEFAULT 0 NOT NULL,
  held NUMBER(18) DEFAULT 0 NOT NULL,
  UNIQUE(uid_ref,market),
  CHECK(held>=0 AND (cash>=0 OR uid_ref IS NULL))
);

CREATE TABLE prices (
  market NUMBER(18) REFERENCES markets,
  symbol VARCHAR2(10) REFERENCES instruments,
  tick NUMBER(18),
  mark NUMBER(18) NOT NULL CHECK(mark>0),
  stamp NUMBER(18) NOT NULL,
  bid_left NUMBER(10) NOT NULL CHECK(bid_left>=0),
  ask_left NUMBER(10) NOT NULL CHECK(ask_left>=0),
  PRIMARY KEY(market,symbol,tick)
);

CREATE TABLE positions (
  aid NUMBER(18) REFERENCES accounts,
  symbol VARCHAR2(10) REFERENCES instruments,
  qty NUMBER(10) DEFAULT 0 NOT NULL,
  held NUMBER(10) DEFAULT 0 NOT NULL,
  basis NUMBER(18) DEFAULT 0 NOT NULL,
  realised NUMBER(18) DEFAULT 0 NOT NULL,
  PRIMARY KEY(aid,symbol),
  CHECK(qty>=held AND held>=0 AND basis>=0)
);

CREATE TABLE orders (
  id NUMBER(18) PRIMARY KEY,
  aid NUMBER(18) REFERENCES accounts NOT NULL,
  symbol VARCHAR2(10) REFERENCES instruments NOT NULL,
  side VARCHAR2(4) NOT NULL CHECK(side IN ('BUY','SELL')),
  kind VARCHAR2(6) NOT NULL CHECK(kind IN ('MARKET','LIMIT')),
  qty NUMBER(10) NOT NULL CHECK(qty>0),
  cap NUMBER(18) NOT NULL,
  filled NUMBER(10) DEFAULT 0 NOT NULL,
  status VARCHAR2(12) NOT NULL,
  reason VARCHAR2(80),
  request_key VARCHAR2(80) NOT NULL,
  stamp NUMBER(18) NOT NULL,
  UNIQUE(aid,request_key),
  CHECK(filled BETWEEN 0 AND qty)
);

CREATE INDEX open_book ON orders(symbol,status,side,id);
CREATE TABLE trades (
  id NUMBER(18) PRIMARY KEY,
  buy_id NUMBER(18) REFERENCES orders,
  sell_id NUMBER(18) REFERENCES orders,
  qty NUMBER(10) NOT NULL CHECK(qty>0),
  price NUMBER(18) NOT NULL CHECK(price>0),
  stamp NUMBER(18) NOT NULL,
  CHECK(buy_id IS NOT NULL OR sell_id IS NOT NULL)
);

CREATE TABLE cash_ledger (
  id NUMBER(18) PRIMARY KEY,
  src NUMBER(18) REFERENCES accounts NOT NULL,
  dst NUMBER(18) REFERENCES accounts NOT NULL,
  src_bucket VARCHAR2(4) CHECK(src_bucket IN ('cash','held')) NOT NULL,
  dst_bucket VARCHAR2(4) CHECK(dst_bucket IN ('cash','held')) NOT NULL,
  amount NUMBER(18) NOT NULL CHECK(amount>0),
  memo VARCHAR2(40) NOT NULL,
  ref_id NUMBER(18),
  stamp NUMBER(18) NOT NULL
);

CREATE INDEX ledger_source ON cash_ledger(src,id);
CREATE INDEX ledger_target ON cash_ledger(dst,id);
CREATE TABLE watchlists (
  uid_ref NUMBER(18) REFERENCES users,
  symbol VARCHAR2(10) REFERENCES instruments,
  PRIMARY KEY(uid_ref,symbol)
);

CREATE TABLE flags (
  id NUMBER(18) PRIMARY KEY,
  aid NUMBER(18) REFERENCES accounts,
  rule_name VARCHAR2(80),
  stamp NUMBER(18)
);

CREATE TABLE samples (
  id NUMBER(18) PRIMARY KEY,
  aid NUMBER(18) REFERENCES accounts,
  equity NUMBER(18),
  stamp NUMBER(18)
);

CREATE INDEX account_samples ON samples(aid,id);
CREATE TABLE cancellations (
  order_id NUMBER(18) PRIMARY KEY REFERENCES orders,
  stamp NUMBER(18) NOT NULL
);
