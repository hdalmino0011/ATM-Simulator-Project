from django.shortcuts import render, redirect
from .oop_models import ATMService, ATMTransactionError

SESSION_KEY = "expressbank_atm_session_v9"


def _load_service(request):
    raw_state = request.session.get(SESSION_KEY)
    return ATMService.from_session_data(raw_state)


def _save_service(request, service):
    request.session[SESSION_KEY] = service.to_session_data()
    request.session.modified = True


def _clear_ui_messages(request):
    request.session.pop("error_message", None)
    request.session.pop("success_message", None)


def atm_dashboard(request):
    service = _load_service(request)
    _save_service(request, service)

    screen = request.session.get("screen", "welcome")
    if screen not in ("welcome", "card_pin", "manual_login") and not service.current_account:
        screen = "welcome"
        request.session["screen"] = "welcome"

    active_card = service.get_active_card_profile()
    detected_card = service.get_detected_card_profile()
    pending_action = request.session.get("pending_action", "withdraw")
    pending_amount = request.session.get("pending_amount", 0.0)
    cash_input_value = request.session.pop("cash_input_value", "")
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

    context = {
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
        "receipt_summary": request.session.get("receipt_summary", ""),
        "completed_hint": request.session.get("completed_hint", "Would you like to perform another transaction?"),
        "inq_receipt_note": request.session.get("inq_receipt_note", "Account funds and applicable limits"),
        "error_message": request.session.pop("error_message", None),
        "success_message": request.session.pop("success_message", None),
        "show_card_modal": request.session.get("show_card_modal", False),
        "has_receipt": bool(request.session.get("last_receipt")),
        "claimed_receipt": request.session.pop("claimed_receipt", None),
        "selected_card_status": selected_card_status,
        "card_slot_status": card_slot_status,
        "cash_input_value": cash_input_value,
    }
    return render(request, "atm/index.html", context)


def navigate_view(request):
    if request.method == "POST":
        service = _load_service(request)
        target = request.POST.get("target", "welcome")
        _clear_ui_messages(request)
        request.session["show_card_modal"] = False

        if target == "open_card_modal":
            request.session["show_card_modal"] = True
        elif target == "close_card_modal":
            request.session["show_card_modal"] = False
        elif target == "enter_card_slot":
            if not service.current_account:
                if service.selected_card_id:
                    request.session["screen"] = "card_pin"
                else:
                    request.session["show_card_modal"] = True
        elif target in ("welcome", "manual_login"):
            request.session["screen"] = target
        elif target == "menu" and service.current_account:
            request.session["screen"] = "menu"
        elif target in ("withdraw", "deposit", "inquire", "history") and service.current_account:
            request.session["pending_action"] = target
            request.session["screen"] = "account_type"
        request.session.modified = True
    return redirect("atm_dashboard")


def select_card_view(request):
    if request.method == "POST":
        service = _load_service(request)
        card_id = request.POST.get("card_id", "")
        _clear_ui_messages(request)
        if card_id in service.CARD_CATALOG:
            service.logout()
            service.selected_card_id = card_id
            _save_service(request, service)
            request.session["show_card_modal"] = False
            request.session["screen"] = "card_pin"
            request.session.modified = True
    return redirect("atm_dashboard")


def login_view(request):
    if request.method == "POST":
        service = _load_service(request)
        card_id = request.POST.get("card_id", "").strip() or None
        pin_code = request.POST.get("pin_code", "")
        if card_id and card_id in service.CARD_CATALOG:
            acc_num = service.CARD_CATALOG[card_id]["account_number"]
            fallback_screen = "card_pin"
        else:
            acc_num = request.POST.get("account_number", "")
            fallback_screen = "manual_login"
        try:
            service.login(acc_num, pin_code, card_id=card_id)
            _save_service(request, service)
            request.session["screen"] = "menu"
            request.session["show_card_modal"] = False
        except ATMTransactionError as exc:
            request.session["error_message"] = exc.message
            request.session["screen"] = fallback_screen
        request.session.modified = True
    return redirect("atm_dashboard")


def select_account_view(request):
    if request.method == "POST":
        service = _load_service(request)
        account_kind = request.POST.get("account_type", "savings")
        try:
            acc = service.select_account_type(account_kind)
            _save_service(request, service)
            action = request.session.get("pending_action", "withdraw")
            if action in ("withdraw", "deposit"):
                request.session["screen"] = "cash"
            elif action == "inquire":
                request.session["pending_amount"] = 0.0
                request.session["receipt_summary"] = (
                    f"Balance Inquiry for {acc.account_type} ({acc.masked_account_number})."
                )
                request.session["screen"] = "receipt_prompt"
            elif action == "history":
                request.session["screen"] = "history"
        except ATMTransactionError as exc:
            request.session["error_message"] = exc.message
            request.session["screen"] = "welcome"
        request.session.modified = True
    return redirect("atm_dashboard")


def _handle_cash_submission(request, action_name):
    service = _load_service(request)
    preset = request.POST.get("preset_amount", "").strip()
    if preset:
        request.session["cash_input_value"] = preset
        request.session["screen"] = "cash"
        request.session.modified = True
        return redirect("atm_dashboard")

    raw_amount = request.POST.get("amount", "")
    request.session["pending_action"] = action_name
    try:
        amount, fee_info = service.validate_cash_action(action_name, raw_amount)
        acc = service.current_account
        total_debit = round(amount + fee_info["total_fee"], 2) if action_name == "withdraw" else amount
        op_label = "Withdrawal" if action_name == "withdraw" else "Deposit"
        request.session["pending_amount"] = amount
        request.session["receipt_summary"] = (
            f"{op_label} of ₱ {amount:,.2f} from {acc.account_type} "
            f"(Total Fees: ₱ {fee_info['total_fee']:,.2f} · Total Debit: ₱ {total_debit:,.2f})."
        )
        request.session["screen"] = "receipt_prompt"
    except ATMTransactionError as exc:
        request.session["error_message"] = exc.message
        request.session["cash_input_value"] = raw_amount
        request.session["screen"] = "cash"
    request.session.modified = True
    return redirect("atm_dashboard")


def deposit_view(request):
    if request.method == "POST":
        return _handle_cash_submission(request, "deposit")
    return redirect("atm_dashboard")


def withdraw_view(request):
    if request.method == "POST":
        return _handle_cash_submission(request, "withdraw")
    return redirect("atm_dashboard")


def confirm_transaction_view(request):
    if request.method == "POST":
        service = _load_service(request)
        wants_receipt = request.POST.get("wants_receipt") == "yes"
        action = request.session.get("pending_action", "withdraw")
        pending_amount = request.session.get("pending_amount", 0.0)
        try:
            if action == "withdraw":
                fee_info = service.compute_fees(pending_amount, "withdraw")
                tx = service.perform_withdrawal(pending_amount)
                _save_service(request, service)
                if wants_receipt:
                    request.session["last_receipt"] = service.build_receipt(
                        "Cash Withdrawal", "withdraw", pending_amount, fee_info, tx.transaction_id
                    )
                    request.session["completed_hint"] = (
                        "Receipt ready at bottom-left CLAIM RECEIPT slot. Perform another transaction?"
                    )
                else:
                    request.session["completed_hint"] = "Would you like to perform another transaction?"
                request.session["success_message"] = f"Withdrawal of ₱ {pending_amount:,.2f} completed."
                request.session["screen"] = "completed"
            elif action == "deposit":
                fee_info = service.compute_fees(pending_amount, "deposit")
                tx = service.perform_deposit(pending_amount)
                _save_service(request, service)
                if wants_receipt:
                    request.session["last_receipt"] = service.build_receipt(
                        "Cash Deposit", "deposit", pending_amount, fee_info, tx.transaction_id
                    )
                    request.session["completed_hint"] = (
                        "Receipt ready at bottom-left CLAIM RECEIPT slot. Perform another transaction?"
                    )
                else:
                    request.session["completed_hint"] = "Would you like to perform another transaction?"
                request.session["success_message"] = f"Deposit of ₱ {pending_amount:,.2f} completed."
                request.session["screen"] = "completed"
            elif action == "inquire":
                acc = service.current_account
                if wants_receipt:
                    fee_info = service.compute_fees(0.0, "inquire")
                    request.session["last_receipt"] = service.build_receipt(
                        "Balance Inquiry", "inquire", 0.0, fee_info, f"INQ-{acc.account_number[-3:]}"
                    )
                    request.session["inq_receipt_note"] = "Receipt ready at bottom-left CLAIM RECEIPT slot"
                else:
                    request.session["inq_receipt_note"] = "Account funds and applicable limits"
                request.session["screen"] = "inquire"
        except ATMTransactionError as exc:
            request.session["error_message"] = exc.message
            request.session["screen"] = "cash"
        request.session.modified = True
    return redirect("atm_dashboard")


def balance_inquiry_view(request):
    service = _load_service(request)
    if service.current_account:
        request.session["inquiry"] = service.current_account.inquire_balance()
        request.session["screen"] = "inquire"
        request.session.modified = True
    return redirect("atm_dashboard")


def claim_receipt_view(request):
    if request.method == "POST":
        receipt = request.session.pop("last_receipt", None)
        if receipt:
            request.session["claimed_receipt"] = receipt
        request.session.modified = True
    return redirect("atm_dashboard")


def logout_view(request):
    if request.method == "POST":
        service = _load_service(request)
        service.logout()
        _save_service(request, service)
        request.session.pop("last_receipt", None)
        request.session.pop("claimed_receipt", None)
        request.session["show_card_modal"] = False
        request.session["screen"] = "welcome"
        _clear_ui_messages(request)
        request.session.modified = True
    return redirect("atm_dashboard")
