from browser import document, html, window, timer
import json
try:
    from atm_app.oop_models import Account, ATMService, ATMTransactionError
except ImportError:
    from oop_models import Account, ATMService, ATMTransactionError

STORAGE_KEY = "expressbank_kiosk_atm_v9"
RECEIPTS_STORAGE_KEY = "expressbank_kiosk_receipts_v9"


def save_storage(svc):
    window.localStorage.setItem(STORAGE_KEY, json.dumps(svc.serialize_accounts()))


def save_receipts_storage(svc):
    window.localStorage.setItem(RECEIPTS_STORAGE_KEY, json.dumps(svc.pending_receipts))


def load_storage(svc):
    raw = window.localStorage.getItem(STORAGE_KEY)
    if raw:
        try:
            data = json.loads(raw)
            if svc.load_accounts_data(data):
                return
        except Exception:
            pass
    save_storage(svc)


def load_receipts_storage(svc):
    raw = window.localStorage.getItem(RECEIPTS_STORAGE_KEY)
    if raw:
        try:
            items = json.loads(raw)
            if isinstance(items, list):
                svc.pending_receipts = [dict(r) for r in items if isinstance(r, dict)]
                return
        except Exception:
            pass
    svc.pending_receipts = []


service = ATMService()
load_storage(service)
load_receipts_storage(service)
document["fascia-terminal-label"].text = f"Terminal {service.terminal_id} · 24/7 Self-Service"
current_slide = 0


def fmt_php(val):
    return f"₱ {val:,.2f}"


def update_carousel(slide_idx):
    global current_slide
    current_slide = slide_idx % 4
    offset = current_slide * 25
    document["welcome-carousel-track"].style.transform = f"translateX(-{offset}%)"
    for bar in document.select(".carousel-bar"):
        idx = int(bar.attrs["data-slide"])
        if idx == current_slide:
            bar.class_name = "carousel-bar active"
        else:
            bar.class_name = "carousel-bar"


def advance_carousel():
    update_carousel(current_slide + 1)


timer.set_interval(advance_carousel, 5000)


def show_screen(screen_id, show_header=False):
    all_screens = [
        "screen-welcome",
        "screen-card-pin",
        "screen-manual-login",
        "screen-loading",
        "screen-menu",
        "screen-account-type",
        "screen-cash",
        "screen-receipt-prompt",
        "screen-completed",
        "screen-inquire",
        "screen-history",
        "screen-thankyou",
    ]
    if show_header:
        document["atm-header-bar"].class_name = "atm-screen-header"
    else:
        document["atm-header-bar"].class_name = "atm-screen-header hidden"

    for sid in all_screens:
        if sid == screen_id:
            if sid == "screen-welcome":
                document[sid].class_name = "welcome-screen"
            elif sid in ("screen-loading", "screen-receipt-prompt", "screen-completed", "screen-thankyou"):
                document[sid].class_name = "center-prompt-box"
            else:
                document[sid].class_name = ""
        else:
            document[sid].class_name = "hidden"


def run_with_loading(title, subtitle, delay_ms, next_fn, keep_header=True):
    document["atm-loading-title"].text = title
    document["atm-loading-sub"].text = subtitle
    show_screen("screen-loading", show_header=keep_header)
    timer.set_timeout(next_fn, delay_ms)


def sync_receipt_hardware_state():
    btn = document["btn-claim-receipt"]
    housing = document["receipt-slot-housing"]
    status = document["receipt-slot-status"]
    count = service.unclaimed_receipt_count()
    if count > 0:
        btn.disabled = False
        btn.class_name = "btn-hardware-metal receipt-active"
        housing.class_name = "slot-housing receipt-slot-ready"
        if count == 1:
            status.text = "Receipt Ready — Click to Claim"
        else:
            status.text = f"{count} Receipts Ready — Click to Claim"
    else:
        btn.disabled = True
        btn.class_name = "btn-hardware-metal"
        housing.class_name = "slot-housing"
        status.text = "No Transaction"


def update_card_hardware_labels():
    if service.selected_card_id and service.selected_card_id in service.CARD_CATALOG:
        c = service.CARD_CATALOG[service.selected_card_id]
        kind_lbl = "International" if c["type"] == "international" else "Local"
        document["selected-card-status"].text = f"****{c['masked_pan'][-4:]} · {kind_lbl}"
        if service.logged_in_card:
            document["card-slot-status"].text = f"Card Inserted: {c['masked_pan']}"
        else:
            document["card-slot-status"].text = f"Card Detected: {c['masked_pan']}"
    else:
        document["selected-card-status"].text = "Choose from 4 Cards"
        document["card-slot-status"].text = "Ready for Card Insertion"


def update_cash_fee_preview(_ev=None):
    action = service.pending_action or "withdraw"
    raw_val = document["input-tx-amount"].value
    try:
        amt = float(str(raw_val).replace(",", "").strip()) if raw_val else 0.0
    except Exception:
        amt = 0.0
    if amt < 0:
        amt = 0.0

    fees = service.compute_fees(amt, action)
    is_intl = fees["card_type"] == "international"
    document["fee-prev-class"].text = "International Card" if is_intl else "Local Card"
    document["fee-prev-acct"].text = fmt_php(fees["account_fee"])

    if action == "deposit":
        document["fee-prev-net-label"].text = "Deposit Fee"
        document["fee-prev-net"].text = fmt_php(0.0)
        document["fee-prev-fx-row"].class_name = "fee-preview-row hidden"
        document["fee-prev-total"].text = fmt_php(amt)
        return

    if is_intl:
        document["fee-prev-net-label"].text = "Intl Withdrawal Fee ($3.50 or 1.75%)"
        document["fee-prev-net"].text = fmt_php(fees["intl_withdrawal_fee"])
        document["fee-prev-fx-row"].class_name = "fee-preview-row"
        document["fee-prev-fx"].text = fmt_php(fees["fx_conversion_fee"])
    else:
        document["fee-prev-net-label"].text = "Local Bank Fee"
        document["fee-prev-net"].text = fmt_php(fees["local_bank_fee"])
        document["fee-prev-fx-row"].class_name = "fee-preview-row hidden"

    total_debit = round(amt + fees["total_fee"], 2) if amt > 0 else 0.0
    document["fee-prev-total"].text = fmt_php(total_debit)


def refresh_atm_data():
    acc = service.current_account
    if not acc:
        return
    card = service.get_active_card_profile()
    kind_text = "International Card" if card["type"] == "international" else "Local Card"

    document["atm-holder-name"].text = acc.holder_name
    document["atm-account-meta"].text = f"{acc.account_type} · Account #{acc.masked_account_number} · {kind_text}"

    info = acc.inquire_balance()
    fees = service.compute_fees(0, "withdraw")
    document["inq-acc-num"].text = f"{info['account_number']} ({card['masked_pan']})"
    document["inq-acc-type"].text = info["account_type"]
    document["inq-balance"].text = fmt_php(info["balance"])
    document["inq-withdrawable"].text = fmt_php(info["max_withdrawable"])
    document["inq-maint"].text = fmt_php(info["maintaining_balance"])
    if fees["card_type"] == "international":
        document["inq-fee"].text = f"{fmt_php(info['withdrawal_fee'])} + $3.50/1.75% + 3% FX"
    elif fees["local_bank_fee"] > 0:
        document["inq-fee"].text = f"{fmt_php(info['withdrawal_fee'])} + {fmt_php(fees['local_bank_fee'])} Local Bank"
    else:
        document["inq-fee"].text = fmt_php(info["withdrawal_fee"])

    document["history-view-heading"].text = f"Transaction History ({acc.account_type})"
    tbody = document["tx-history-tbody"]
    tbody.clear()
    for tx in acc.transactions:
        row = html.TR()
        row <= html.TD(tx.transaction_id, Class="tabular-nums")
        row <= html.TD(tx.tx_type)
        row <= html.TD(tx.timestamp, Class="clean-row-meta")
        row <= html.TD(fmt_php(tx.amount), Class="tabular-nums", style={"textAlign": "right"})
        row <= html.TD(fmt_php(tx.fee), Class="tabular-nums", style={"textAlign": "right"})
        row <= html.TD(fmt_php(tx.balance_after), Class="tabular-nums", style={"textAlign": "right", "color": "#0284c7"})
        tbody <= row


def open_card_selector(_ev=None):
    is_logged_in = bool(service.logged_in_card)
    for btn in document.select(".bank-card"):
        cid = btn.attrs["data-card-id"]
        c = service.CARD_CATALOG.get(cid)
        if c:
            pan_els = btn.select(".bank-card-pan")
            acct_els = btn.select(".bank-card-acct")
            if pan_els:
                pan_els[0].text = c["masked_pan"] if is_logged_in else c["full_pan"]
            if acct_els:
                acct_lbl = Account.mask_account_number(c["account_number"]) if is_logged_in else c["account_number"]
                acct_els[0].text = f"Acct #{acct_lbl}"
        theme = btn.class_name.replace(" selected-card", "")
        if cid == service.selected_card_id:
            btn.class_name = theme + " selected-card"
        else:
            btn.class_name = theme
    document["modal-card-selector"].class_name = "modal-backdrop"


def close_card_selector(_ev=None):
    document["modal-card-selector"].class_name = "modal-backdrop hidden"


def on_pick_card(btn):
    cid = btn.attrs["data-card-id"]
    service.logout()
    service.selected_card_id = cid
    detected = service.get_detected_card_profile()
    update_card_hardware_labels()
    sync_receipt_hardware_state()
    close_card_selector()

    document["det-card-title"].text = detected["title"]
    document["det-card-holder"].text = detected["masked_holder"]
    document["det-card-account"].text = detected["masked_account"]
    document["det-card-pan"].text = detected["masked_pan"]
    document["det-card-meta"].text = f"{detected['classification']} · {detected['network']} · BIN {detected['bin']}"
    document["det-card-classification"].text = detected["classification"]
    document["det-card-wd-fee"].text = detected["wd_fee_label"]
    document["det-card-fx-fee"].text = detected["fx_fee_label"]

    document["card-pin-error"].class_name = "feedback-banner error hidden"
    document["input-card-pin"].value = ""

    def show_detected_pin():
        show_screen("screen-card-pin", show_header=False)
        document["input-card-pin"].focus()

    run_with_loading(
        "Reading Card Chip...",
        f"Detecting {detected['network']} card classification",
        550,
        show_detected_pin,
        keep_header=False,
    )


def on_enter_card_slot(_ev):
    if service.current_account:
        return
    if service.selected_card_id and service.selected_card_id in service.CARD_CATALOG:
        for b in document.select(".bank-card"):
            if b.attrs["data-card-id"] == service.selected_card_id:
                on_pick_card(b)
                return
    open_card_selector()


def on_card_pin_login(_ev):
    document["card-pin-error"].class_name = "feedback-banner error hidden"
    pin_code = document["input-card-pin"].value
    card = service.get_active_card_profile()

    def finish():
        try:
            acc = service.login(card["account_number"], pin_code, card_id=card["id"])
            document["input-card-pin"].value = ""
            update_card_hardware_labels()
            kind_lbl = "International Card" if card["type"] == "international" else "Local Card"
            document["atm-holder-name"].text = acc.holder_name
            document["atm-account-meta"].text = f"{kind_lbl} · {card['masked_pan']}"
            show_screen("screen-menu", show_header=True)
        except ATMTransactionError as exc:
            show_screen("screen-card-pin", show_header=False)
            document["card-pin-error"].class_name = "feedback-banner error"
            document["card-pin-error-msg"].text = exc.message

    run_with_loading("Verifying Card PIN...", "Authenticating with card issuer", 700, finish, keep_header=False)


def on_manual_login(_ev):
    document["login-error"].class_name = "feedback-banner error hidden"
    acc_num = document["input-account-number"].value
    pin_code = document["input-pin-code"].value

    def finish():
        try:
            acc = service.login(acc_num, pin_code)
            document["input-account-number"].value = ""
            document["input-pin-code"].value = ""
            card = service.get_active_card_profile()
            update_card_hardware_labels()
            kind_lbl = "International Card" if card["type"] == "international" else "Local Card"
            document["atm-holder-name"].text = acc.holder_name
            document["atm-account-meta"].text = f"{kind_lbl} · Account #{Account.mask_account_number(service.logged_in_card)}"
            show_screen("screen-menu", show_header=True)
        except ATMTransactionError as exc:
            show_screen("screen-manual-login", show_header=False)
            document["login-error"].class_name = "feedback-banner error"
            document["login-error-msg"].text = exc.message

    run_with_loading("Verifying Credentials...", "Please wait while we access your account", 700, finish, keep_header=False)


def trigger_thankyou_and_exit(_ev=None):
    show_screen("screen-thankyou", show_header=False)

    def back_to_welcome():
        service.logout()
        document["input-tx-amount"].value = ""
        sync_receipt_hardware_state()
        update_card_hardware_labels()
        show_screen("screen-welcome", show_header=False)

    timer.set_timeout(back_to_welcome, 1800)


def on_another_yes(_ev):
    run_with_loading(
        "Loading Main Menu...",
        "Please wait a moment",
        450,
        lambda: show_screen("screen-menu", show_header=True),
        keep_header=True,
    )


def prompt_account_type(action_name):
    service.pending_action = action_name
    show_screen("screen-account-type", show_header=True)


def on_choose_account_type(kind):
    acc = service.select_account_type(kind)
    refresh_atm_data()
    action = service.pending_action

    if action in ("withdraw", "deposit"):
        document["cash-error"].class_name = "feedback-banner error hidden"
        document["input-tx-amount"].value = ""
        if action == "withdraw":
            document["cash-screen-title"].text = f"Withdraw Cash ({acc.account_type})"
            document["cash-screen-sub"].text = "Enter withdrawal amount or choose a preset denomination"
            document["btn-confirm-cash"].text = "Continue"
        else:
            document["cash-screen-title"].text = f"Deposit Cash ({acc.account_type})"
            document["cash-screen-sub"].text = "Enter deposit amount or choose a preset denomination"
            document["btn-confirm-cash"].text = "Continue"
        update_cash_fee_preview()
        run_with_loading(
            f"Accessing {acc.account_type}...",
            "Preparing cash terminal",
            450,
            lambda: show_screen("screen-cash", show_header=True),
            keep_header=True,
        )
    elif action == "inquire":
        service.pending_amount = 0.0
        document["receipt-prompt-summary"].text = f"Balance Inquiry for {acc.account_type} ({acc.masked_account_number})."
        show_screen("screen-receipt-prompt", show_header=True)
    elif action == "history":
        run_with_loading(
            f"Loading {acc.account_type} Transactions...",
            "Please wait",
            450,
            lambda: show_screen("screen-history", show_header=True),
            keep_header=True,
        )


def on_confirm_cash(_ev):
    acc = service.current_account
    if not acc:
        return
    document["cash-error"].class_name = "feedback-banner error hidden"
    raw_amt = document["input-tx-amount"].value
    try:
        amount, fee_info = service.validate_cash_action(service.pending_action, raw_amt)
        service.pending_amount = amount
        total_debit = round(amount + fee_info["total_fee"], 2) if service.pending_action == "withdraw" else amount
        bills = Account.format_bill_breakdown(amount)
        if service.pending_action == "withdraw":
            document["receipt-prompt-summary"].text = (
                f"Withdrawal of {fmt_php(amount)} from {acc.account_type} "
                f"(Bills: {bills} · Total Fees: {fmt_php(fee_info['total_fee'])} · Total Debit: {fmt_php(total_debit)})."
            )
        else:
            document["receipt-prompt-summary"].text = (
                f"Deposit of {fmt_php(amount)} into {acc.account_type} "
                f"(Bills: {bills} · Total Fees: {fmt_php(0.0)})."
            )
        show_screen("screen-receipt-prompt", show_header=True)
    except ATMTransactionError as exc:
        document["cash-error"].class_name = "feedback-banner error"
        document["cash-error-msg"].text = exc.message


def populate_receipt(tx_type_label, action_name, amount, fee_info, ref_id):
    receipt = service.build_receipt(tx_type_label, action_name, amount, fee_info, ref_id)
    service.add_receipt(receipt)
    save_receipts_storage(service)
    sync_receipt_hardware_state()


def finalize_transaction(wants_receipt):
    acc = service.current_account
    action = service.pending_action

    def execute_and_transition():
        try:
            if action == "withdraw":
                amt = service.pending_amount
                fee_info = service.compute_fees(amt, "withdraw")
                tx = service.perform_withdrawal(amt)
                save_storage(service)
                refresh_atm_data()
                if wants_receipt:
                    populate_receipt("Cash Withdrawal", "withdraw", amt, fee_info, tx.transaction_id)
                    document["completed-receipt-hint"].text = "Receipt ready at bottom-left CLAIM RECEIPT slot. Perform another transaction?"
                else:
                    document["completed-receipt-hint"].text = "Would you like to perform another transaction?"
                document["input-tx-amount"].value = ""
                show_screen("screen-completed", show_header=True)
            elif action == "deposit":
                amt = service.pending_amount
                fee_info = service.compute_fees(amt, "deposit")
                tx = service.perform_deposit(amt)
                save_storage(service)
                refresh_atm_data()
                if wants_receipt:
                    populate_receipt("Cash Deposit", "deposit", amt, fee_info, tx.transaction_id)
                    document["completed-receipt-hint"].text = "Receipt ready at bottom-left CLAIM RECEIPT slot. Perform another transaction?"
                else:
                    document["completed-receipt-hint"].text = "Would you like to perform another transaction?"
                document["input-tx-amount"].value = ""
                show_screen("screen-completed", show_header=True)
            elif action == "inquire":
                refresh_atm_data()
                if wants_receipt:
                    fee_info = service.compute_fees(0.0, "inquire")
                    populate_receipt("Balance Inquiry", "inquire", 0.0, fee_info, f"INQ-{acc.account_number[-3:]}")
                    document["inq-receipt-note"].text = "Receipt ready at bottom-left CLAIM RECEIPT slot"
                else:
                    document["inq-receipt-note"].text = "Account funds and applicable limits"
                show_screen("screen-inquire", show_header=True)
        except ATMTransactionError as exc:
            show_screen("screen-cash", show_header=True)
            document["cash-error"].class_name = "feedback-banner error"
            document["cash-error-msg"].text = exc.message

    run_with_loading(
        "Processing Transaction...",
        "Finalizing with ExpressBank host",
        700,
        execute_and_transition,
        keep_header=True,
    )


def open_receipt_modal(_ev):
    rec = service.claim_next_receipt()
    save_receipts_storage(service)
    sync_receipt_hardware_state()
    if not rec:
        return
    document["rec-terminal-id"].text = rec["terminal_id"]
    document["rec-datetime"].text = rec["datetime"]
    document["rec-card-pan"].text = rec["card_pan"]
    document["rec-card-type"].text = rec["card_type"]
    document["rec-acct-type"].text = rec["acct_type"]
    document["rec-tx-type"].text = rec["tx_type"]
    document["rec-amount"].text = fmt_php(rec["amount"])
    document["rec-acct-fee"].text = fmt_php(rec["account_fee"])

    if rec["is_intl"] and rec["tx_type"] == "Cash Withdrawal":
        document["rec-local-fee-row"].class_name = "receipt-line hidden"
        document["rec-intl-fee-row"].class_name = "receipt-line"
        document["rec-fx-fee-row"].class_name = "receipt-line"
        document["rec-intl-fee"].text = fmt_php(rec["intl_withdrawal_fee"])
        document["rec-fx-fee"].text = fmt_php(rec["fx_conversion_fee"])
    elif rec["local_bank_fee"] > 0 and rec["tx_type"] == "Cash Withdrawal":
        document["rec-local-fee-row"].class_name = "receipt-line"
        document["rec-intl-fee-row"].class_name = "receipt-line hidden"
        document["rec-fx-fee-row"].class_name = "receipt-line hidden"
        document["rec-local-fee"].text = fmt_php(rec["local_bank_fee"])
    else:
        document["rec-local-fee-row"].class_name = "receipt-line hidden"
        document["rec-intl-fee-row"].class_name = "receipt-line hidden"
        document["rec-fx-fee-row"].class_name = "receipt-line hidden"

    document["rec-total-debited"].text = fmt_php(rec["total_debited"])
    document["rec-avail-balance"].text = fmt_php(rec["avail_balance"])
    document["rec-auth-code"].text = rec["auth_code"]
    document["rec-ref-id"].text = rec["ref_id"]

    document["modal-receipt"].class_name = "modal-backdrop"


def close_receipt_modal(_ev):
    document["modal-receipt"].class_name = "modal-backdrop hidden"


def on_card_pin_keydown(ev):
    if getattr(ev, "key", "") == "Enter" or getattr(ev, "keyCode", 0) == 13:
        ev.preventDefault()
        on_card_pin_login(ev)


def on_manual_keydown(ev):
    if getattr(ev, "key", "") == "Enter" or getattr(ev, "keyCode", 0) == 13:
        ev.preventDefault()
        on_manual_login(ev)


for bar in document.select(".carousel-bar"):
    def bind_bar(b):
        def h(_ev):
            update_carousel(int(b.attrs["data-slide"]))
        b.bind("click", h)
    bind_bar(bar)

for cbtn in document.select(".bank-card"):
    def bind_card(b):
        def h(_ev):
            on_pick_card(b)
        b.bind("click", h)
    bind_card(cbtn)

document["btn-welcome-select-card"].bind("click", open_card_selector)
document["btn-welcome-manual"].bind("click", lambda _e: show_screen("screen-manual-login", show_header=False))
document["btn-manual-back"].bind("click", lambda _e: show_screen("screen-welcome", show_header=False))

document["btn-select-card"].bind("click", open_card_selector)
document["btn-close-card-modal"].bind("click", close_card_selector)
document["btn-enter-card"].bind("click", on_enter_card_slot)

document["btn-card-login"].bind("click", on_card_pin_login)
document["input-card-pin"].bind("keydown", on_card_pin_keydown)
document["btn-card-pin-cancel"].bind("click", lambda _e: show_screen("screen-welcome", show_header=False))
document["btn-switch-card-in-pin"].bind("click", open_card_selector)

document["btn-login"].bind("click", on_manual_login)
document["input-account-number"].bind("keydown", on_manual_keydown)
document["input-pin-code"].bind("keydown", on_manual_keydown)

document["btn-logout"].bind("click", trigger_thankyou_and_exit)

document["opt-withdraw"].bind("click", lambda _e: prompt_account_type("withdraw"))
document["opt-deposit"].bind("click", lambda _e: prompt_account_type("deposit"))
document["opt-inquire"].bind("click", lambda _e: prompt_account_type("inquire"))
document["opt-history"].bind("click", lambda _e: prompt_account_type("history"))

document["btn-choose-savings"].bind("click", lambda _e: on_choose_account_type("savings"))
document["btn-choose-checking"].bind("click", lambda _e: on_choose_account_type("checking"))
document["btn-cancel-acct-type"].bind("click", lambda _e: show_screen("screen-menu", show_header=True))

def on_amount_input(_ev=None):
    el = document["input-tx-amount"]
    raw = el.value
    formatted = Account.format_amount_input(raw)
    if formatted != raw:
        try:
            caret = el.selectionStart
        except Exception:
            caret = None
        el.value = formatted
        if caret is not None:
            non_commas = len(raw[:caret].replace(",", ""))
            new_pos = 0
            seen = 0
            while new_pos < len(formatted) and seen < non_commas:
                if formatted[new_pos] != ",":
                    seen += 1
                new_pos += 1
            try:
                el.setSelectionRange(new_pos, new_pos)
            except Exception:
                pass
    update_cash_fee_preview()


def on_amount_keydown(ev):
    if getattr(ev, "key", "") == "Enter" or getattr(ev, "keyCode", 0) == 13:
        ev.preventDefault()
        on_confirm_cash(ev)


document["btn-back-from-cash"].bind("click", lambda _e: show_screen("screen-menu", show_header=True))
document["btn-confirm-cash"].bind("click", on_confirm_cash)
document["input-tx-amount"].bind("input", on_amount_input)
document["input-tx-amount"].bind("keydown", on_amount_keydown)

document["btn-receipt-yes"].bind("click", lambda _e: finalize_transaction(True))
document["btn-receipt-no"].bind("click", lambda _e: finalize_transaction(False))

document["btn-claim-receipt"].bind("click", open_receipt_modal)
document["btn-close-receipt"].bind("click", close_receipt_modal)
document["btn-print-receipt"].bind("click", lambda _e: window.print())

for ybtn in document.select(".btn-another-yes"):
    ybtn.bind("click", on_another_yes)

for nbtn in document.select(".btn-another-no"):
    nbtn.bind("click", trigger_thankyou_and_exit)

for qbtn in document.select(".quick-amt"):
    def bind_q(b):
        def h(_ev):
            document["input-tx-amount"].value = Account.format_amount_input(b.attrs["data-amt"])
            update_cash_fee_preview()
        b.bind("click", h)
    bind_q(qbtn)

for kbtn in document.select(".num-key"):
    def bind_k(b):
        def h(_ev):
            cur = document["input-tx-amount"].value
            document["input-tx-amount"].value = Account.format_amount_input(cur + b.attrs["data-key"])
            update_cash_fee_preview()
        b.bind("click", h)
    bind_k(kbtn)


def clear_tx_amount(_ev):
    document["input-tx-amount"].value = ""
    update_cash_fee_preview()


document["key-clear"].bind("click", clear_tx_amount)
sync_receipt_hardware_state()
