import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

# Simplified PAN utilities
# - Clean input
# - Validate with regex (strict or loose)
# - Flag simple adjacent repetition and sequential runs
# - Categorize and detect duplicates in a list

# Regex options
PAN_REGEX_LOOSE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
PAN_REGEX_STRICT = re.compile(r"^[A-Z]{3}[CPHFATBLJGE][A-Z][0-9]{4}[A-Z]$")

# Pattern thresholds
MIN_REPEAT_RUN = 3
MIN_SEQ_LETTERS_RUN = 3
MIN_SEQ_DIGITS_RUN = 4

PAN_TYPE_MAP: Dict[str, str] = {
    "P": "Individual",
    "C": "Company",
    "H": "Hindu Undivided Family (HUF)",
    "F": "Firm",
    "A": "Association of Persons (AOP)",
    "T": "Trust",
    "B": "Body of Individuals (BOI)",
    "L": "Local Authority",
    "J": "Artificial Juridical Person",
    "G": "Government",
    "E": "Limited Liability Partnership (LLP)",
}


def clean_pan(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip().upper()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    return re.sub(r"[^A-Z0-9]", "", text)


def is_valid_pan(pan: Optional[str], strict: bool = True) -> bool:
    if not pan or len(pan) != 10:
        return False
    regex = PAN_REGEX_STRICT if strict else PAN_REGEX_LOOSE
    return regex.match(pan) is not None


def pan_type(pan: Optional[str]) -> Optional[Tuple[str, Optional[str]]]:
    if not pan or len(pan) != 10:
        return None
    code = pan[3]
    return code, PAN_TYPE_MAP.get(code)


def has_adjacent_repetition(s: str, min_run: int = MIN_REPEAT_RUN) -> bool:
    if not s:
        return False
    return re.search(rf"(.)\1{{{min_run - 1},}}", s) is not None


def _has_arithmetic_run(seq: List[int], run_len: int, step: int) -> bool:
    if run_len <= 1 or len(seq) < run_len:
        return False
    for i in range(0, len(seq) - run_len + 1):
        if all(seq[j] - seq[j - 1] == step for j in range(i + 1, i + run_len)):
            return True
    return False


def has_sequential_letters(letters: str, min_run: int = MIN_SEQ_LETTERS_RUN) -> bool:
    if len(letters) < min_run:
        return False
    pos = [ord(c) - ord("A") for c in letters]
    return _has_arithmetic_run(pos, min_run, +1) or _has_arithmetic_run(pos, min_run, -1)


def has_sequential_digits(digits: str, min_run: int = MIN_SEQ_DIGITS_RUN) -> bool:
    if len(digits) < min_run:
        return False
    seq = [ord(c) - ord("0") for c in digits]
    return _has_arithmetic_run(seq, min_run, +1) or _has_arithmetic_run(seq, min_run, -1)


def categorize_pan(cleaned: Optional[str], strict: bool = True) -> Tuple[str, List[str]]:
    issues: List[str] = []
    if cleaned is None:
        issues.append("missing_value")
        return "missing", issues

    if not is_valid_pan(cleaned, strict=strict):
        issues.append("invalid_format")
        return "invalid_format", issues

    letters_first5 = cleaned[:5]
    digits_mid4 = cleaned[5:9]

    if has_adjacent_repetition(cleaned):
        issues.append(f"adjacent_repetition_run>={MIN_REPEAT_RUN}")
    if has_sequential_letters(letters_first5):
        issues.append(f"sequential_letters_run>={MIN_SEQ_LETTERS_RUN}")
    if has_sequential_digits(digits_mid4):
        issues.append(f"sequential_digits_run>={MIN_SEQ_DIGITS_RUN}")

    if issues:
        return "invalid_pattern", issues

    return "valid", issues


def process_pans(values: Iterable[Any], strict: bool = True) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    first_index_for_pan: Dict[str, int] = {}

    # First pass: build cleaned values and preliminary categorization
    prelim: List[Dict[str, Any]] = []
    for idx, value in enumerate(values):
        cleaned = clean_pan(value)
        category, issues = categorize_pan(cleaned, strict=strict)
        type_info = pan_type(cleaned)
        prelim.append({
            "index": idx,
            "original": value,
            "cleaned": cleaned,
            "valid": category == "valid",
            "category": category,
            "issues": issues.copy(),
            "pan_type_code": type_info[0] if type_info else None,
            "pan_type_label": type_info[1] if type_info else None,
            "is_duplicate": False,
            "duplicate_of_index": None,
        })

    # Second pass: mark duplicates on already valid-length cleaned values
    for row in prelim:
        cleaned = row["cleaned"]
        if cleaned and len(cleaned) == 10:
            if cleaned in first_index_for_pan:
                row["is_duplicate"] = True
                row["duplicate_of_index"] = first_index_for_pan[cleaned]
                if "missing_value" not in row["issues"] and "invalid_format" not in row["issues"]:
                    # Only overwrite category to duplicate if it was otherwise valid or pattern-invalid
                    row["category"] = "duplicate"
                row["issues"].append(f"duplicate_of_index={row['duplicate_of_index']}")
            else:
                first_index_for_pan[cleaned] = row["index"]

    rows.extend(prelim)
    return rows


if __name__ == "__main__":
    sample = [
        "ABCDE1234F",      # valid structure; may flag sequential letters ABC (len>=3)
        "acbpe1234g",      # cleaned and valid
        "AAAAB1111Z",      # repetition and digits repetition
        "BNZAA2312J",      # valid
        "BNZAA2312J",      # duplicate
        "   bnz-aa-2312 j  ",  # duplicate after cleaning
        "",                # missing
        None,               # missing
        "ABCD1234EF",      # invalid format
        "ABCPE123G",       # invalid length
        "ABKPL0000Z",      # digits repetition
        "XYZCE2345R",      # sequential digits 2345
    ]

    for row in process_pans(sample, strict=True):
        print(row)