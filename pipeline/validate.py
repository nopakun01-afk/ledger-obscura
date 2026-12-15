"""Stage 2 - validate: stop the run (no LINE to customers, owner is alerted) when scraped data looks wrong.
More checks from PROTOCOL.md section 7 (price coverage, bucket jumps, date going backwards) belong here."""


def check_nvdr_rows(nvdr_clean, cfg):
    if len(nvdr_clean) < cfg.get("minNvdrRows", 50):
        raise ValueError(f"NVDR table too small ({len(nvdr_clean)} rows) — page layout or 'All' button changed?")


def resolve_data_date(data_date, now_bkk):
    if data_date is None:
        print("Could not read data date from SET page; using run date")
        data_date = now_bkk.date()
    return data_date
