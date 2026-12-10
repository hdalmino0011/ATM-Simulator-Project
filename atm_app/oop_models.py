from datetime import datetime
import random


class ATMTransactionError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


class InvalidAmountError(ATMTransactionError):
    pass


class InsufficientFundsError(ATMTransactionError):
    pass


class WithdrawalLimitError(ATMTransactionError):
    pass


class MaintainingBalanceError(ATMTransactionError):
    pass


class Transaction:
    def __init__(self, transaction_id, tx_type, amount, fee, balance_after, timestamp=None):
        self._transaction_id = str(transaction_id)
        self._tx_type = str(tx_type)
        self._amount = round(float(amount), 2)
        self._fee = round(float(fee), 2)
        self._balance_after = round(float(balance_after), 2)
        self._timestamp = timestamp or datetime.now().strftime("%b %d, %Y %I:%M %p")

    @property
    def transaction_id(self):
        return self._transaction_id

    @property
    def tx_type(self):
        return self._tx_type

    @property
    def amount(self):
        return self._amount

    @property
    def fee(self):
        return self._fee

    @property
    def balance_after(self):
        return self._balance_after

    @property
    def timestamp(self):
        return self._timestamp

    @property
    def formatted_amount(self):
        return f"{self._amount:,.2f}"

    @property
    def formatted_fee(self):
        return f"{self._fee:,.2f}"

    @property
    def formatted_balance_after(self):
        return f"{self._balance_after:,.2f}"

    def to_dict(self):
        return {
            "transaction_id": self._transaction_id,
            "tx_type": self._tx_type,
            "amount": self._amount,
            "fee": self._fee,
            "balance_after": self._balance_after,
            "timestamp": self._timestamp,
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            transaction_id=data["transaction_id"],
            tx_type=data["tx_type"],
            amount=data["amount"],
            fee=data.get("fee", 0.0),
            balance_after=data["balance_after"],
            timestamp=data.get("timestamp"),
        )


class Account:
    MAINTAINING_BALANCE = 0.00
    WITHDRAWAL_LIMIT = 25000.00
    WITHDRAWAL_FEE = 0.00
    ALLOWED_DENOMINATIONS = (1000, 500, 100)
    MIN_DENOMINATION = 100

    def __init__(self, account_number, holder_name, pin, starting_balance, account_type="Standard Account", transactions=None):
        self._account_number = str(account_number).strip()
        self._holder_name = str(holder_name).strip()
        self._pin = str(pin).strip()
        self._balance = round(float(starting_balance), 2)
        self._account_type = account_type
        self._transactions = list(transactions) if transactions else []

    @staticmethod
    def mask_account_number(acc_num):
        s = str(acc_num or "").strip()
        if len(s) <= 4:
            return s
        return ("*" * (len(s) - 4)) + s[-4:]

    @staticmethod
    def mask_holder_name(name):
        parts = str(name or "").strip().split()
        if not parts:
            return "Protected"
        return " ".join((p[0] + ("*" * max(2, len(p) - 1))) for p in parts)

    @property
    def account_number(self):
        return self._account_number

    @property
    def masked_account_number(self):
        return self.mask_account_number(self._account_number)

    @property
    def holder_name(self):
        return self._holder_name

    @property
    def balance(self):
        return self._balance

    @property
    def formatted_balance(self):
        return f"{self._balance:,.2f}"

    @property
    def account_type(self):
        return self._account_type

    @property
    def transactions(self):
        return list(self._transactions)

    def verify_pin(self, input_pin):
        if input_pin is None:
            return False
        entered = str(input_pin)
        return entered.isdigit() and entered == self._pin

    @staticmethod
    def format_amount_input(raw_value):
        if raw_value is None:
            return ""
        text = str(raw_value)
        if text == "":
            return ""
        cleaned = text.replace(",", "")
        if cleaned.count(".") > 1:
            return text
        if "." in cleaned:
            int_part, dec_part = cleaned.split(".", 1)
            if (int_part == "" or int_part.isdigit()) and (dec_part == "" or dec_part.isdigit()):
                formatted_int = f"{int(int_part):,}" if int_part != "" else ""
                return f"{formatted_int}.{dec_part}"
            return text
        if cleaned.isdigit():
            return f"{int(cleaned):,}"
        return text

    @staticmethod
    def parse_positive_amount(raw_value, operation_name="Transaction"):
        if raw_value is None or str(raw_value).strip() == "":
            raise InvalidAmountError(f"{operation_name} rejected: Please enter an amount.")
        try:
            clean_str = str(raw_value).replace(",", "").strip()
            amount = float(clean_str)
        except (ValueError, TypeError):
            raise InvalidAmountError(f"{operation_name} rejected: '{raw_value}' is not a valid numeric amount.")
        if amount != amount or amount == float("inf") or amount == float("-inf") or amount <= 0:
            raise InvalidAmountError(f"{operation_name} rejected: Amount must be greater than PHP 0.00.")
        whole_amount = int(amount)
        if amount != whole_amount or whole_amount % Account.MIN_DENOMINATION != 0:
            raise InvalidAmountError(
                f"{operation_name} rejected: Only multiples of PHP 100 (PHP 100, PHP 500, and PHP 1,000 bills) are accepted."
            )
        return float(whole_amount)

    @staticmethod
    def get_bill_breakdown(amount):
        remaining = int(round(float(amount)))
        breakdown = {}
        for denom in Account.ALLOWED_DENOMINATIONS:
            count = remaining // denom
            if count > 0:
                breakdown[denom] = count
                remaining -= count * denom
        return breakdown

    @staticmethod
    def format_bill_breakdown(amount):
        parts = [f"{cnt} x ₱{denom:,}" for denom, cnt in Account.get_bill_breakdown(amount).items()]
        return ", ".join(parts)

    def _record_transaction(self, tx_type, amount, fee=0.0):
        tx_num = len(self._transactions) + 1001
        tx_id = f"TXN-{self._account_number[-3:]}-{tx_num}"
        tx = Transaction(tx_id, tx_type, amount, fee, self._balance)
        self._transactions.insert(0, tx)
        return tx

    def deposit(self, raw_amount):
        amount = self.parse_positive_amount(raw_amount, "Deposit")
        self._balance = round(self._balance + amount, 2)
        return self._record_transaction("Deposit", amount, 0.0)

    def validate_withdrawal(self, raw_amount, extra_fee=0.0):
        amount = self.parse_positive_amount(raw_amount, "Withdrawal")
        total_fee = round(float(extra_fee), 2)
        total_deduction = round(amount + total_fee, 2)
        if total_deduction > self._balance:
            raise InsufficientFundsError("Withdrawal rejected: Insufficient funds.")
        return amount, total_fee, total_deduction

    def withdraw(self, raw_amount, extra_fee=0.0):
        amount, total_fee, total_deduction = self.validate_withdrawal(raw_amount, extra_fee)
        self._balance = round(self._balance - total_deduction, 2)
        return self._record_transaction("Withdrawal", amount, total_fee)

    def get_max_withdrawable(self):
        avail = max(0.0, self._balance)
        return float((int(avail) // self.MIN_DENOMINATION) * self.MIN_DENOMINATION)

    def inquire_balance(self):
        return {
            "account_number": self.masked_account_number,
            "account_type": self._account_type,
            "balance": self._balance,
            "max_withdrawable": self.get_max_withdrawable(),
            "maintaining_balance": self.MAINTAINING_BALANCE,
            "withdrawal_fee": self.WITHDRAWAL_FEE,
        }

    def to_dict(self):
        return {
            "class_name": self.__class__.__name__,
            "account_number": self._account_number,
            "masked_account_number": self.masked_account_number,
            "holder_name": self._holder_name,
            "pin": self._pin,
            "balance": self._balance,
            "account_type": self._account_type,
            "transactions": [t.to_dict() for t in self._transactions],
        }


class SavingsAccount(Account):
    MAINTAINING_BALANCE = 500.00
    WITHDRAWAL_LIMIT = 20000.00
    WITHDRAWAL_FEE = 0.00

    def __init__(self, account_number, holder_name, pin="", starting_balance=15000.00, transactions=None):
        super().__init__(account_number, holder_name, pin, starting_balance, "Savings Account", transactions)

    def get_max_withdrawable(self):
        avail = max(0.0, round(self._balance - self.MAINTAINING_BALANCE, 2))
        raw = min(avail, self.WITHDRAWAL_LIMIT)
        return float((int(raw) // self.MIN_DENOMINATION) * self.MIN_DENOMINATION)

    def validate_withdrawal(self, raw_amount, extra_fee=0.0):
        amount = self.parse_positive_amount(raw_amount, "Withdrawal")
        if amount > self.WITHDRAWAL_LIMIT:
            raise WithdrawalLimitError(
                f"Withdrawal rejected: Exceeds Savings limit of PHP {self.WITHDRAWAL_LIMIT:,.2f}."
            )
        total_fee = round(float(extra_fee), 2)
        total_deduction = round(amount + total_fee, 2)
        if total_deduction > self._balance:
            raise InsufficientFundsError(
                f"Withdrawal rejected: Insufficient funds to cover PHP {amount:,.2f} plus PHP {total_fee:,.2f} fee."
            )
        projected = round(self._balance - total_deduction, 2)
        if projected < self.MAINTAINING_BALANCE:
            raise MaintainingBalanceError(
                f"Withdrawal rejected: PHP {self.MAINTAINING_BALANCE:,.2f} maintaining balance required."
            )
        return amount, total_fee, total_deduction

    def withdraw(self, raw_amount, extra_fee=0.0):
        amount, total_fee, total_deduction = self.validate_withdrawal(raw_amount, extra_fee)
        self._balance = round(self._balance - total_deduction, 2)
        return self._record_transaction("Withdrawal", amount, total_fee)


class CheckingAccount(Account):
    MAINTAINING_BALANCE = 0.00
    WITHDRAWAL_LIMIT = 50000.00
    WITHDRAWAL_FEE = 15.00

    def __init__(self, account_number, holder_name, pin="", starting_balance=25000.00, transactions=None):
        super().__init__(account_number, holder_name, pin, starting_balance, "Checking Account", transactions)

    def get_max_withdrawable(self):
        if self._balance <= self.WITHDRAWAL_FEE:
            return 0.0
        raw = min(round(self._balance - self.WITHDRAWAL_FEE, 2), self.WITHDRAWAL_LIMIT)
        return float((int(raw) // self.MIN_DENOMINATION) * self.MIN_DENOMINATION)

    def validate_withdrawal(self, raw_amount, extra_fee=0.0):
        amount = self.parse_positive_amount(raw_amount, "Withdrawal")
        if amount > self.WITHDRAWAL_LIMIT:
            raise WithdrawalLimitError(
                f"Withdrawal rejected: Exceeds Checking limit of PHP {self.WITHDRAWAL_LIMIT:,.2f}."
            )
        total_fee = round(self.WITHDRAWAL_FEE + float(extra_fee), 2)
        total_deduction = round(amount + total_fee, 2)
        if total_deduction > self._balance:
            raise InsufficientFundsError(
                f"Withdrawal rejected: Insufficient funds to cover withdrawal plus PHP {total_fee:,.2f} total fee."
            )
        return amount, total_fee, total_deduction

    def withdraw(self, raw_amount, extra_fee=0.0):
        amount, total_fee, total_deduction = self.validate_withdrawal(raw_amount, extra_fee)
        self._balance = round(self._balance - total_deduction, 2)
        return self._record_transaction("Withdrawal", amount, total_fee)


class ATMService:
    USD_EXCHANGE_RATE = 58.00
    INTL_USD_FEE = 3.50
    INTL_PCT_FEE = 0.0175
    INTL_FX_FEE = 0.03

    CARD_CATALOG = {
        "local_debit": {
            "id": "local_debit",
            "title": "ExpressBank Everyday Debit",
            "issuer": "ExpressBank",
            "card_kind": "Debit Card",
            "theme": "card-theme-local-debit",
            "valid_thru": "08/29",
            "type": "local",
            "bin": "421900",
            "full_pan": "4219 0010 0000 0248",
            "masked_pan": "**** **** **** 0248",
            "network": "Mastercard",
            "account_number": "100000248",
            "holder_name": "Hanz Dalmino",
            "local_bank_fee": 0.00,
        },
        "local_gold": {
            "id": "local_gold",
            "title": "MetroGold Premier Credit",
            "issuer": "MetroGold Bank",
            "card_kind": "Premier Credit Card",
            "theme": "card-theme-local-gold",
            "valid_thru": "11/28",
            "type": "local",
            "bin": "542810",
            "full_pan": "5428 1020 0000 0519",
            "masked_pan": "**** **** **** 0519",
            "network": "Visa",
            "account_number": "200000519",
            "holder_name": "Kristof Badayos",
            "local_bank_fee": 18.00,
        },
        "intl_platinum": {
            "id": "intl_platinum",
            "title": "GlobalPass Platinum Travel",
            "issuer": "GlobalPass Bank",
            "card_kind": "Platinum Travel Card",
            "theme": "card-theme-intl-platinum",
            "valid_thru": "04/30",
            "type": "international",
            "bin": "453288",
            "full_pan": "4532 8830 0000 1234",
            "masked_pan": "**** **** **** 1234",
            "network": "Mastercard",
            "account_number": "300000814",
            "holder_name": "April Dianne Calvo",
            "local_bank_fee": 0.00,
        },
        "intl_silver": {
            "id": "intl_silver",
            "title": "CitiReach Classic ATM",
            "issuer": "CitiReach Bank",
            "card_kind": "Classic ATM Card",
            "theme": "card-theme-intl-silver",
            "valid_thru": "09/29",
            "type": "international",
            "bin": "529104",
            "full_pan": "5291 0440 0000 5678",
            "masked_pan": "**** **** **** 5678",
            "network": "BancNet",
            "account_number": "400000932",
            "holder_name": "Diana Sismar",
            "local_bank_fee": 0.00,
        },
    }

    def __init__(self, accounts=None, active_type="savings", logged_in_card=None, selected_card_id=None, terminal_id=None, pending_receipts=None):
        self.accounts = accounts if accounts else self._create_predefined_accounts()
        self.active_type = active_type if active_type in ("savings", "checking") else "savings"
        self.logged_in_card = logged_in_card if (logged_in_card in self.accounts) else None
        self.selected_card_id = selected_card_id if (selected_card_id in self.CARD_CATALOG) else None
        self.terminal_id = terminal_id or self.generate_terminal_id()
        self.current_account = self.accounts[self.logged_in_card][self.active_type] if self.logged_in_card else None
        self.pending_action = None
        self.pending_amount = None
        self.pending_receipts = [dict(r) for r in pending_receipts if isinstance(r, dict)] if isinstance(pending_receipts, list) else []

    @property
    def last_receipt(self):
        return self.pending_receipts[0] if self.pending_receipts else None

    def add_receipt(self, receipt):
        if isinstance(receipt, dict):
            self.pending_receipts.append(dict(receipt))

    def claim_next_receipt(self):
        if not self.pending_receipts:
            return None
        return self.pending_receipts.pop(0)

    def has_unclaimed_receipts(self):
        return len(self.pending_receipts) > 0

    def unclaimed_receipt_count(self):
        return len(self.pending_receipts)

    @staticmethod
    def generate_terminal_id():
        return f"EB-ATM-{random.randint(1040, 9899)}"

    @staticmethod
    def generate_auth_code():
        chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        return "AUTH-" + "".join(random.choice(chars) for _ in range(5))

    @staticmethod
    def _create_predefined_accounts():
        sa1 = SavingsAccount("100000248", "Hanz Dalmino", "248159", 15000.00)
        sa1._record_transaction("Opening Balance", 15000.00, 0.0)
        ca1 = CheckingAccount("100000248", "Hanz Dalmino", "248159", 25000.00)
        ca1._record_transaction("Opening Balance", 25000.00, 0.0)

        sa2 = SavingsAccount("200000519", "Kristof Badayos", "5194", 20000.00)
        sa2._record_transaction("Opening Balance", 20000.00, 0.0)
        ca2 = CheckingAccount("200000519", "Kristof Badayos", "5194", 35000.00)
        ca2._record_transaction("Opening Balance", 35000.00, 0.0)

        sa3 = SavingsAccount("300000814", "April Dianne Calvo", "090525", 45000.00)
        sa3._record_transaction("Opening Balance", 45000.00, 0.0)
        ca3 = CheckingAccount("300000814", "April Dianne Calvo", "090525", 60000.00)
        ca3._record_transaction("Opening Balance", 60000.00, 0.0)

        sa4 = SavingsAccount("400000932", "Diana Sismar", "9327", 30000.00)
        sa4._record_transaction("Opening Balance", 30000.00, 0.0)
        ca4 = CheckingAccount("400000932", "Diana Sismar", "9327", 40000.00)
        ca4._record_transaction("Opening Balance", 40000.00, 0.0)

        return {
            "100000248": {"savings": sa1, "checking": ca1},
            "200000519": {"savings": sa2, "checking": ca2},
            "300000814": {"savings": sa3, "checking": ca3},
            "400000932": {"savings": sa4, "checking": ca4},
        }

    def get_active_card_profile(self):
        if self.selected_card_id and self.selected_card_id in self.CARD_CATALOG:
            return self.CARD_CATALOG[self.selected_card_id]
        return self.CARD_CATALOG["local_debit"]

    def get_card_display_list(self):
        is_logged = bool(self.logged_in_card)
        cards = []
        for cid in ("local_debit", "local_gold", "intl_platinum", "intl_silver"):
            c = dict(self.CARD_CATALOG[cid])
            c["display_pan"] = c["masked_pan"] if is_logged else c["full_pan"]
            c["display_account"] = Account.mask_account_number(c["account_number"]) if is_logged else c["account_number"]
            c["is_selected"] = cid == self.selected_card_id
            cards.append(c)
        return cards

    def get_detected_card_profile(self):
        card = dict(self.get_active_card_profile())
        card["masked_holder"] = Account.mask_holder_name(card["holder_name"])
        card["masked_account"] = Account.mask_account_number(card["account_number"])
        card["classification"] = "International Card" if card["type"] == "international" else "Local Card"
        if card["type"] == "international":
            card["wd_fee_label"] = "$3.50 (₱203) or 1.75%"
            card["fx_fee_label"] = "3.00% FX Conversion"
        else:
            card["wd_fee_label"] = f"₱ {card['local_bank_fee']:,.2f}"
            card["fx_fee_label"] = "0.00% (PHP Local)"
        return card

    def compute_network_fees(self, amount, card_id=None):
        cid = card_id or self.selected_card_id or "local_debit"
        card = self.CARD_CATALOG.get(cid, self.CARD_CATALOG["local_debit"])
        amt = round(float(amount), 2) if amount else 0.0
        if amt < 0:
            amt = 0.0
        if card["type"] == "international":
            usd_min_php = round(self.INTL_USD_FEE * self.USD_EXCHANGE_RATE, 2)
            pct_php = round(amt * self.INTL_PCT_FEE, 2)
            intl_withdrawal_fee = max(usd_min_php, pct_php) if amt > 0 else usd_min_php
            fx_fee = round(amt * self.INTL_FX_FEE, 2)
            return {
                "card_type": "international",
                "local_bank_fee": 0.00,
                "intl_withdrawal_fee": intl_withdrawal_fee,
                "fx_conversion_fee": fx_fee,
                "total_network_fee": round(intl_withdrawal_fee + fx_fee, 2),
            }
        local_fee = round(card.get("local_bank_fee", 0.0), 2)
        return {
            "card_type": "local",
            "local_bank_fee": local_fee,
            "intl_withdrawal_fee": 0.00,
            "fx_conversion_fee": 0.00,
            "total_network_fee": local_fee,
        }

    def compute_fees(self, raw_amount, action_name="withdraw"):
        card = self.get_active_card_profile()
        acc = self.current_account
        acct_fee = round(acc.WITHDRAWAL_FEE, 2) if (acc and action_name == "withdraw") else 0.00
        if action_name != "withdraw":
            return {
                "card_type": card["type"],
                "account_fee": 0.00,
                "local_bank_fee": 0.00,
                "intl_withdrawal_fee": 0.00,
                "fx_conversion_fee": 0.00,
                "network_fee": 0.00,
                "total_fee": 0.00,
            }
        try:
            amt = float(str(raw_amount).replace(",", "").strip()) if raw_amount else 0.0
        except (ValueError, TypeError):
            amt = 0.0
        net = self.compute_network_fees(amt)
        return {
            "card_type": net["card_type"],
            "account_fee": acct_fee,
            "local_bank_fee": net["local_bank_fee"],
            "intl_withdrawal_fee": net["intl_withdrawal_fee"],
            "fx_conversion_fee": net["fx_conversion_fee"],
            "network_fee": net["total_network_fee"],
            "total_fee": round(acct_fee + net["total_network_fee"], 2),
        }

    def login(self, raw_acc, raw_pin, card_id=None):
        acc_in = str(raw_acc or "").strip()
        pin_in = "" if raw_pin is None else str(raw_pin)
        if card_id:
            if not pin_in:
                raise ATMTransactionError("Please enter your PIN code.")
        else:
            if not acc_in and not pin_in:
                raise ATMTransactionError("Please enter both your Account Number and PIN Code.")
            if not acc_in:
                raise ATMTransactionError("Please enter your Account Number.")
            if not pin_in:
                raise ATMTransactionError("Please enter your PIN code.")

        normalized = acc_in.replace(" ", "").replace("-", "")
        if not normalized.isdigit() or len(normalized) < 9:
            raise ATMTransactionError("Account Number must be at least 9 digits.")

        if not pin_in.isdigit() or len(pin_in) not in (4, 6):
            raise ATMTransactionError("Invalid PIN Code. Enter your exact assigned 4-digit or 6-digit PIN.")

        if normalized not in self.accounts:
            raise ATMTransactionError("Invalid Account Number or PIN Code.")

        user_accounts = self.accounts[normalized]
        sa = user_accounts["savings"]
        ca = user_accounts["checking"]
        if not (sa.verify_pin(pin_in) and ca.verify_pin(pin_in)):
            raise ATMTransactionError("Incorrect PIN Code. Access denied.")

        self.logged_in_card = normalized
        if card_id and card_id in self.CARD_CATALOG:
            self.selected_card_id = card_id
        else:
            for cid, cinfo in self.CARD_CATALOG.items():
                if cinfo["account_number"] == normalized:
                    self.selected_card_id = cid
                    break
        self.active_type = "savings"
        self.current_account = user_accounts["savings"]
        return self.current_account

    def logout(self):
        self.logged_in_card = None
        self.selected_card_id = None
        self.current_account = None
        self.active_type = "savings"
        self.pending_action = None
        self.pending_amount = None

    def select_account_type(self, kind):
        if not self.logged_in_card:
            raise ATMTransactionError("Please sign in first.")
        self.active_type = "checking" if kind == "checking" else "savings"
        self.current_account = self.accounts[self.logged_in_card][self.active_type]
        return self.current_account

    def validate_cash_action(self, action_name, raw_amount):
        if not self.current_account:
            raise ATMTransactionError("Please sign in first.")
        if action_name == "withdraw":
            fee_info = self.compute_fees(raw_amount, "withdraw")
            amount, _tf, _td = self.current_account.validate_withdrawal(raw_amount, extra_fee=fee_info["network_fee"])
            return amount, fee_info
        amount = Account.parse_positive_amount(raw_amount, "Deposit")
        fee_info = self.compute_fees(amount, "deposit")
        return amount, fee_info

    def perform_deposit(self, raw_amount):
        if not self.current_account:
            raise ATMTransactionError("Please sign in first.")
        return self.current_account.deposit(raw_amount)

    def perform_withdrawal(self, raw_amount):
        if not self.current_account:
            raise ATMTransactionError("Please sign in first.")
        amount = Account.parse_positive_amount(raw_amount, "Withdrawal")
        fee_info = self.compute_network_fees(amount)
        return self.current_account.withdraw(amount, extra_fee=fee_info["total_network_fee"])

    def build_receipt(self, tx_type_label, action_name, amount, fee_info, ref_id):
        card = self.get_active_card_profile()
        acc = self.current_account
        total_debited = round(amount + fee_info["total_fee"], 2) if action_name == "withdraw" else round(amount, 2)
        return {
            "terminal_id": self.terminal_id,
            "datetime": datetime.now().strftime("%b %d, %Y %I:%M %p"),
            "card_pan": card["masked_pan"],
            "card_type": "International Card" if card["type"] == "international" else "Local Card",
            "acct_type": acc.account_type,
            "tx_type": tx_type_label,
            "amount": amount,
            "account_fee": fee_info["account_fee"],
            "local_bank_fee": fee_info["local_bank_fee"],
            "intl_withdrawal_fee": fee_info["intl_withdrawal_fee"],
            "fx_conversion_fee": fee_info["fx_conversion_fee"],
            "is_intl": fee_info["card_type"] == "international",
            "total_debited": total_debited,
            "avail_balance": acc.balance,
            "auth_code": self.generate_auth_code(),
            "ref_id": ref_id,
        }

    def serialize_accounts(self):
        serialized = {}
        for card_num, pair in self.accounts.items():
            serialized[card_num] = {
                "savings": pair["savings"].to_dict(),
                "checking": pair["checking"].to_dict(),
            }
        return serialized

    @classmethod
    def deserialize_accounts(cls, accounts_data):
        if not isinstance(accounts_data, dict):
            return None
        rebuilt = {}
        for card_num, pair in accounts_data.items():
            if not isinstance(pair, dict) or "savings" not in pair or "checking" not in pair:
                return None
            s_data = pair["savings"]
            c_data = pair["checking"]
            if "pin" not in s_data or "pin" not in c_data:
                return None
            s_txs = [Transaction.from_dict(t) for t in s_data.get("transactions", [])]
            c_txs = [Transaction.from_dict(t) for t in c_data.get("transactions", [])]
            rebuilt[card_num] = {
                "savings": SavingsAccount(s_data["account_number"], s_data["holder_name"], s_data["pin"], s_data["balance"], s_txs),
                "checking": CheckingAccount(c_data["account_number"], c_data["holder_name"], c_data["pin"], c_data["balance"], c_txs),
            }
        if not all(k in rebuilt for k in ("100000248", "200000519", "300000814", "400000932")):
            return None
        return rebuilt

    def load_accounts_data(self, accounts_data):
        rebuilt = self.deserialize_accounts(accounts_data)
        if rebuilt:
            self.accounts = rebuilt
            return True
        return False

    def to_session_data(self):
        return {
            "active_type": self.active_type,
            "logged_in_card": self.logged_in_card,
            "selected_card_id": self.selected_card_id,
            "terminal_id": self.terminal_id,
            "accounts": self.serialize_accounts(),
            "pending_receipts": list(self.pending_receipts),
        }

    @classmethod
    def from_session_data(cls, data):
        if not data or "accounts" not in data:
            return cls()
        rebuilt = cls.deserialize_accounts(data.get("accounts"))
        if not rebuilt:
            return cls()
        return cls(
            accounts=rebuilt,
            active_type=data.get("active_type", "savings"),
            logged_in_card=data.get("logged_in_card"),
            selected_card_id=data.get("selected_card_id"),
            terminal_id=data.get("terminal_id"),
            pending_receipts=data.get("pending_receipts"),
        )