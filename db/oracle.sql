CREATE OR REPLACE FUNCTION available_cash(p_account NUMBER) RETURN NUMBER AS
  result NUMBER;
BEGIN
  SELECT cash INTO result FROM accounts WHERE id=p_account;
  RETURN result;
END;
/
CREATE OR REPLACE PROCEDURE post_transfer(
 p_id NUMBER,p_src NUMBER,p_dst NUMBER,p_from VARCHAR2,p_to VARCHAR2,
 p_amount NUMBER,p_memo VARCHAR2,p_ref NUMBER,p_stamp NUMBER
) AS
  same_market NUMBER;
BEGIN
  SELECT COUNT(*) INTO same_market FROM accounts a JOIN accounts b ON a.market=b.market
    WHERE a.id=p_src AND b.id=p_dst;
  IF same_market<>1 OR p_amount<>TRUNC(p_amount) THEN
    raise_application_error(-20001,'Invalid transfer');
  END IF;
  INSERT INTO cash_ledger VALUES(p_id,p_src,p_dst,p_from,p_to,p_amount,p_memo,p_ref,p_stamp);
  IF p_from='cash' THEN
    UPDATE accounts SET cash=cash-p_amount WHERE id=p_src;
  ELSE
    UPDATE accounts SET held=held-p_amount WHERE id=p_src;
  END IF;
  IF p_to='cash' THEN
    UPDATE accounts SET cash=cash+p_amount WHERE id=p_dst;
  ELSE
    UPDATE accounts SET held=held+p_amount WHERE id=p_dst;
  END IF;
END;
/
CREATE OR REPLACE TRIGGER immutable_ledger BEFORE UPDATE OR DELETE ON cash_ledger
BEGIN
  raise_application_error(-20002,'Use a compensating transfer');
END;
/
CREATE OR REPLACE PROCEDURE settle_fill(
 p_id NUMBER,p_buy NUMBER,p_sell NUMBER,p_qty NUMBER,p_price NUMBER,p_stamp NUMBER,
 p_buyer NUMBER,p_seller NUMBER,p_entry NUMBER
) AS
BEGIN
  INSERT INTO trades VALUES(p_id,p_buy,p_sell,p_qty,p_price,p_stamp);
  post_transfer(p_entry,p_buyer,p_seller,CASE WHEN p_buy IS NULL THEN 'cash' ELSE 'held' END,
    'cash',p_qty*p_price,'Execution',p_id,p_stamp);
END;
/
