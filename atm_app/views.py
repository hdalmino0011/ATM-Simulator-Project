from django.shortcuts import render, redirect
from .operations import (
    load_atm_service,
    dump_atm_service,
    build_dashboard_context,
    execute_card_selection,
    execute_login,
    execute_account_selection,
    execute_cash_validation,
    execute_transaction_confirmation,
    execute_balance_inquiry,
    execute_logout,
)

SESSION_KEY = "expressbank_atm_session_v9"


def _load_service(request):
    return load_atm_service(request.session.get(SESSION_KEY))


def _save_service(request, service):
    request.session[SESSION_KEY] = dump_atm_service(service)
    request.session.modified = True


def _clear_ui_messages(request):
    request.session.pop("error_message", None)
    request.session.pop("success_message", None)


def atm_dashboard(request):
    service = _load_service(request)
    _save_service(request, service)

    session_snapshot = {
        "screen": request.session.get("screen", "welcome"),
        "pending_action": request.session.get("pending_action", "withdraw"),
        "pending_amount": request.session.get("pending_amount", 0.0),
        "cash_input_value": request.session.pop("cash_input_value", ""),
        "receipt_summary": request.session.get("receipt_summary", ""),
        "completed_hint": request.session.get("completed_hint", "Would you like to perform another transaction?"),
        "inq_receipt_note": request.session.get("inq_receipt_note", "Account funds and applicable limits"),
        "error_message": request.session.pop("error_message", None),
        "success_message": request.session.pop("success_message", None),
        "show_card_modal": request.session.get("show_card_modal", False),
        "has_receipt": bool(request.session.get("last_receipt")),
        "claimed_receipt": request.session.pop("claimed_receipt", None),
    }
    context = build_dashboard_context(service, session_snapshot)
    request.session["screen"] = context["screen"]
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
        _clear_ui_messages(request)
        if execute_card_selection(service, request.POST.get("card_id", "")):
            _save_service(request, service)
            request.session["show_card_modal"] = False
            request.session["screen"] = "card_pin"
            request.session.modified = True
    return redirect("atm_dashboard")


def login_view(request):
    if request.method == "POST":
        service = _load_service(request)
        result = execute_login(
            service,
            request.POST.get("card_id", ""),
            request.POST.get("account_number", ""),
            request.POST.get("pin_code", ""),
        )
        if result["ok"]:
            _save_service(request, service)
            request.session["show_card_modal"] = False
        else:
            request.session["error_message"] = result["error"]
        request.session["screen"] = result["screen"]
        request.session.modified = True
    return redirect("atm_dashboard")


def select_account_view(request):
    if request.method == "POST":
        service = _load_service(request)
        pending_action = request.session.get("pending_action", "withdraw")
        result = execute_account_selection(service, request.POST.get("account_type", "savings"), pending_action)
        if result["ok"]:
            _save_service(request, service)
            if "pending_amount" in result:
                request.session["pending_amount"] = result["pending_amount"]
            if "receipt_summary" in result:
                request.session["receipt_summary"] = result["receipt_summary"]
        else:
            request.session["error_message"] = result["error"]
        request.session["screen"] = result["screen"]
        request.session.modified = True
    return redirect("atm_dashboard")


def _handle_cash_submission(request, action_name):
    preset = request.POST.get("preset_amount", "").strip()
    if preset:
        request.session["cash_input_value"] = preset
        request.session["screen"] = "cash"
        request.session.modified = True
        return redirect("atm_dashboard")

    service = _load_service(request)
    raw_amount = request.POST.get("amount", "")
    request.session["pending_action"] = action_name
    result = execute_cash_validation(service, action_name, raw_amount)
    if result["ok"]:
        request.session["pending_amount"] = result["pending_amount"]
        request.session["receipt_summary"] = result["receipt_summary"]
    else:
        request.session["error_message"] = result["error"]
        request.session["cash_input_value"] = result["cash_input_value"]
    request.session["screen"] = result["screen"]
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
        result = execute_transaction_confirmation(
            service,
            request.session.get("pending_action", "withdraw"),
            request.session.get("pending_amount", 0.0),
            request.POST.get("wants_receipt") == "yes",
        )
        if result["ok"]:
            _save_service(request, service)
            if result.get("receipt"):
                request.session["last_receipt"] = result["receipt"]
            if "completed_hint" in result:
                request.session["completed_hint"] = result["completed_hint"]
            if "success_message" in result:
                request.session["success_message"] = result["success_message"]
            if "inq_receipt_note" in result:
                request.session["inq_receipt_note"] = result["inq_receipt_note"]
        else:
            request.session["error_message"] = result["error"]
        request.session["screen"] = result["screen"]
        request.session.modified = True
    return redirect("atm_dashboard")


def balance_inquiry_view(request):
    service = _load_service(request)
    inquiry = execute_balance_inquiry(service)
    if inquiry:
        request.session["inquiry"] = inquiry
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
        execute_logout(service)
        _save_service(request, service)
        request.session.pop("last_receipt", None)
        request.session.pop("claimed_receipt", None)
        request.session["show_card_modal"] = False
        request.session["screen"] = "welcome"
        _clear_ui_messages(request)
        request.session.modified = True
    return redirect("atm_dashboard")
