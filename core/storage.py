from collections import namedtuple
from bisect import bisect_right

Holding = namedtuple(
    "Holding",
    "holding_id manager_cik manager_name issuer_name cusip value_bucket shares market_value",
)
FIELDS = Holding._fields
PERIODS = ("2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")

BUCKET_LABELS = {0: "Micro", 1: "Small", 2: "Medium", 3: "Large", 4: "Mega"}
BUCKET_THRESHOLDS = (100_000, 1_000_000, 10_000_000, 100_000_000)

def bucket_code(value):
    return bisect_right(BUCKET_THRESHOLDS, value)

def bucket_label(value):
    return BUCKET_LABELS[bucket_code(value)]

def coded_record(record):
    return record._replace(value_bucket=bytes([bucket_code(record.market_value)]))

def decoded_record(record):
    return record._replace(value_bucket=BUCKET_LABELS[record.value_bucket[0]])

def validate(record):
    if not isinstance(record, Holding):
        raise ValueError("Expected a Holding record.")
    for field in ("holding_id", "manager_cik", "shares", "market_value"):
        value = getattr(record, field)
        if type(value) is not int or value < (1 if field in ("holding_id", "manager_cik") else 0):
            raise ValueError(field + " must be a valid nonnegative integer (IDs must be positive).")
    for field in ("manager_name", "issuer_name", "cusip"):
        if not isinstance(getattr(record, field), str) or not getattr(record, field).strip():
            raise ValueError(field + " is required.")
    if (
        len(record.cusip) != 9
        or not record.cusip.isalnum()
        or not record.cusip.isascii()
        or record.cusip != record.cusip.upper()
    ):
        raise ValueError("CUSIP must contain nine uppercase ASCII letters/digits.")

class Storage:
    def __init__(self):
        self.records = {}

    def __len__(self):
        return len(self.records)

    def insert(self, record):
        self.records[record.holding_id] = coded_record(record)

    def get(self, holding_id):
        return decoded_record(self.records[holding_id])

    def delete(self, holding_id):
        return decoded_record(self.records.pop(holding_id))