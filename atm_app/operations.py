from .oop_models import Account, ATMService, ATMTransactionError


def load_atm_service(raw_state):
    return ATMService.from_session_data(raw_state)


def dump_atm_service(service):
    return service.to_session_data()


def build_dashboard_context(service, session_data):
    screen = session_data.get("screen", "welcome")
    if screen not in ("welcome", "card_pin", "manual_login") and not service.current_account:
        screen = "welcome"

    active_card = service.get_active_card_profile()
    detected_card = service.get_detected_card_profile()
    pending_action = session_data.get("pending_action", "withdraw")
    pending_amount = session_data.get("pending_amount", 0.0)
    cash_input_value = Account.format_amount_input(session_data.get("cash_input_value", ""))
    inquiry = service.current_account.inquire_balance() if service.current_account else None

    preview_amount = 0.0
    if cash_input_value:
        try:
            preview_amount = max(0.0, float(str(cash_input_value).replace(",", "").strip()))
        except (ValueError, TypeError):
            preview_amount = 0.0
    elif pending_amount:
        preview_amount = pending_amount

    fees = service.compute_fees(preview_amount, pending_action) if service.current_account else None
    if fees:
        if pending_action == "withdraw":
            estimated_total_debit = round(preview_amount + fees["total_fee"], 2) if preview_amount > 0 else fees["total_fee"]
        else:
            estimated_total_debit = round(preview_amount, 2)
    else:
        estimated_total_debit = 0.0

    if inquiry:
        if active_card["type"] == "international":
            inq_fee_label = f"₱ {inquiry['withdrawal_fee']:,.2f} + $3.50/1.75% + 3% FX"
        elif active_card["local_bank_fee"] > 0:
            inq_fee_label = f"₱ {inquiry['withdrawal_fee']:,.2f} + ₱ {active_card['local_bank_fee']:,.2f} Bank Fee"
        else:
            inq_fee_label = f"₱ {inquiry['withdrawal_fee']:,.2f}"
    else:
        inq_fee_label = "₱ 0.00"

    if service.selected_card_id:
        kind_lbl = "International" if active_card["type"] == "international" else "Local"
        selected_card_status = f"****{active_card['masked_pan'][-4:]} · {kind_lbl}"
        if service.logged_in_card:
            card_slot_status = f"Card Inserted: {active_card['masked_pan']}"
        else:
            card_slot_status = f"Card Detected: {active_card['masked_pan']}"
    else:
        selected_card_status = "Choose from 4 Cards"
        card_slot_status = "Ready for Card Insertion"

    return {
        "screen": screen,
        "terminal_id": service.terminal_id,
        "is_logged_in": bool(service.current_account),
        "active_account": service.current_account.to_dict() if service.current_account else None,
        "active_card": active_card,
        "detected_card": detected_card,
        "cards": service.get_card_display_list(),
        "inquiry": inquiry,
        "inq_fee_label": inq_fee_label,
        "fees": fees,
        "estimated_total_debit": estimated_total_debit,
        "pending_action": pending_action,
        "pending_amount": pending_amount,
        "receipt_summary": session_data.get("receipt_summary", ""),
        "completed_hint": session_data.get("completed_hint", "Would you like to perform another transaction?"),
        "inq_receipt_note": session_data.get("inq_receipt_note", "Account funds and applicable limits"),
        "error_message": session_data.get("error_message"),
        "success_message": session_data.get("success_message"),
        "show_card_modal": session_data.get("show_card_modal", False),
        "has_receipt": service.has_unclaimed_receipts(),
        "unclaimed_receipt_count": service.unclaimed_receipt_count(),
        "claimed_receipt": session_data.get("claimed_receipt"),
        "selected_card_status": selected_card_status,
        "card_slot_status": card_slot_status,
        "cash_input_value": cash_input_value,
    }


def execute_card_selection(service, card_id):
    if card_id not in service.CARD_CATALOG:
        return False
    service.logout()
    service.selected_card_id = card_id
    return True


def execute_login(service, card_id, account_number, pin_code):
    clean_card_id = (card_id or "").strip() or None
    if clean_card_id and clean_card_id in service.CARD_CATALOG:
        acc_num = service.CARD_CATALOG[clean_card_id]["account_number"]
        fallback_screen = "card_pin"
    else:
        clean_card_id = None
        acc_num = account_number or ""
        fallback_screen = "manual_login"
    try:
        service.login(acc_num, pin_code, card_id=clean_card_id)
        return {"ok": True, "screen": "menu"}
    except ATMTransactionError as exc:
        return {"ok": False, "screen": fallback_screen, "error": exc.message}


def execute_account_selection(service, account_kind, pending_action):
    try:
        acc = service.select_account_type(account_kind)
    except ATMTransactionError as exc:
        return {"ok": False, "screen": "welcome", "error": exc.message}

    if pending_action in ("withdraw", "deposit"):
        return {"ok": True, "screen": "cash"}
    if pending_action == "inquire":
        return {
            "ok": True,
            "screen": "receipt_prompt",
            "pending_amount": 0.0,
            "receipt_summary": f"Balance Inquiry for {acc.account_type} ({acc.masked_account_number}).",
        }
    if pending_action == "history":
        return {"ok": True, "screen": "history"}
    return {"ok": True, "screen": "menu"}


def execute_cash_validation(service, action_name, raw_amount):
    try:
        amount, fee_info = service.validate_cash_action(action_name, raw_amount)
        acc = service.current_account
        total_debit = round(amount + fee_info["total_fee"], 2) if action_name == "withdraw" else amount
        bills = Account.format_bill_breakdown(amount)
        if action_name == "withdraw":
            summary = (
                f"Withdrawal of ₱ {amount:,.2f} from {acc.account_type} "
                f"(Bills: {bills} · Total Fees: ₱ {fee_info['total_fee']:,.2f} · Total Debit: ₱ {total_debit:,.2f})."
            )
        else:
            summary = (
                f"Deposit of ₱ {amount:,.2f} into {acc.account_type} "
                f"(Bills: {bills} · Total Fees: ₱ 0.00)."
            )
        return {
            "ok": True,
            "screen": "receipt_prompt",
            "pending_amount": amount,
            "receipt_summary": summary,
        }
    except ATMTransactionError as exc:
        return {
            "ok": False,
            "screen": "cash",
            "error": exc.message,
            "cash_input_value": raw_amount,
        }


def execute_transaction_confirmation(service, action_name, pending_amount, wants_receipt):
    try:
        if action_name == "withdraw":
            fee_info = service.compute_fees(pending_amount, "withdraw")
            tx = service.perform_withdrawal(pending_amount)
            receipt = (
                service.build_receipt("Cash Withdrawal", "withdraw", pending_amount, fee_info, tx.transaction_id)
                if wants_receipt
                else None
            )
            if receipt:
                service.add_receipt(receipt)
            hint = (
                "Receipt ready at bottom-left CLAIM RECEIPT slot. Perform another transaction?"
                if wants_receipt
                else "Would you like to perform another transaction?"
            )
            return {
                "ok": True,
                "screen": "completed",
                "receipt": receipt,
                "completed_hint": hint,
                "success_message": f"Withdrawal of ₱ {pending_amount:,.2f} completed.",
            }

        if action_name == "deposit":
            fee_info = service.compute_fees(pending_amount, "deposit")
            tx = service.perform_deposit(pending_amount)
            receipt = (
                service.build_receipt("Cash Deposit", "deposit", pending_amount, fee_info, tx.transaction_id)
                if wants_receipt
                else None
            )
            if receipt:
                service.add_receipt(receipt)
            hint = (
                "Receipt ready at bottom-left CLAIM RECEIPT slot. Perform another transaction?"
                if wants_receipt
                else "Would you like to perform another transaction?"
            )
            return {
                "ok": True,
                "screen": "completed",
                "receipt": receipt,
                "completed_hint": hint,
                "success_message": f"Deposit of ₱ {pending_amount:,.2f} completed.",
            }

        if action_name == "inquire":
            acc = service.current_account
            if not acc:
                raise ATMTransactionError("Please sign in first.")
            if wants_receipt:
                fee_info = service.compute_fees(0.0, "inquire")
                receipt = service.build_receipt(
                    "Balance Inquiry", "inquire", 0.0, fee_info, f"INQ-{acc.account_number[-3:]}"
                )
                service.add_receipt(receipt)
                note = "Receipt ready at bottom-left CLAIM RECEIPT slot"
            else:
                receipt = None
                note = "Account funds and applicable limits"
            return {
                "ok": True,
                "screen": "inquire",
                "receipt": receipt,
                "inq_receipt_note": note,
            }

        return {"ok": True, "screen": "menu"}
    except ATMTransactionError as exc:
        return {"ok": False, "screen": "cash", "error": exc.message}


def execute_balance_inquiry(service):
    if not service.current_account:
        return None
    return service.current_account.inquire_balance()


def execute_logout(service):
    service.logout()
