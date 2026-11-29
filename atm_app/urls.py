from django.urls import path
from . import views

urlpatterns = [
    path("", views.atm_dashboard, name="atm_dashboard"),
    path("navigate/", views.navigate_view, name="navigate"),
    path("card/select/", views.select_card_view, name="select_card"),
    path("login/", views.login_view, name="login"),
    path("select-account/", views.select_account_view, name="select_account"),
    path("deposit/", views.deposit_view, name="deposit"),
    path("withdraw/", views.withdraw_view, name="withdraw"),
    path("confirm/", views.confirm_transaction_view, name="confirm_transaction"),
    path("inquire/", views.balance_inquiry_view, name="balance_inquiry"),
    path("receipt/claim/", views.claim_receipt_view, name="claim_receipt"),
    path("logout/", views.logout_view, name="logout"),
]
