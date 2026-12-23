"""Coded UI test: the Automobile insurance quote on https://sampleapp.tricentis.com.

All data is fake. Run: pytest test_automobile_quote.py -v
"""

import os
import secrets
from datetime import date, timedelta

PASSWORD_ENV = "QUOTE_PASSWORD"
# A throwaway password per run, so none is stored in this file. The fixed prefix
# and suffix satisfy the upper/lower case and digit rule. It must be set before
# tricentis_automation is imported: the SDK's process copies the environment then.
os.environ.setdefault(PASSWORD_ENV, f"Fake{secrets.token_hex(4)}Aa1")

from tricentis_automation import Secret  # noqa: E402

SITE = "https://sampleapp.tricentis.com/"


def assert_step_complete(page, step_id):
    """The navigation badge of a step counts its missing or invalid required fields.

    The site lets you press Next on an incomplete step, so without this check a
    broken step would only show up at the very end. The badge has no id or name of
    its own, hence the CSS selector anchored on the step link's id.
    """
    page.element(css=f"#{step_id} span").verify("0")


def fill_quote_up_to_price(tb, start_date):
    """Fill the first three steps with valid data and choose Gold. Returns the page."""
    with tb.group("Open the site and start an Automobile quote"):
        tb.open(SITE)
        page = tb.web.page()
        page.link(id="nav_automobile").click()
        page.combobox(id="make").verify(True, prop="Visible")

    with tb.group("Enter Vehicle Data"):
        page.combobox(id="make").select("Audi")
        page.textbox(id="engineperformance").input("100")
        page.textbox(id="dateofmanufacture").input("01/15/2020")
        page.combobox(id="numberofseats").select("5")
        page.combobox(id="fuel").select("Petrol")
        page.textbox(id="listprice").input("25000")
        page.textbox(id="licenseplatenumber").input("FAKE123")
        page.textbox(id="annualmileage").input("12000")
        page.textbox(id="licenseplatenumber").verify("FAKE123")
        assert_step_complete(page, "entervehicledata")
        page.button(id="nextenterinsurantdata").click()

    with tb.group("Enter Insurant Data"):
        page.textbox(id="firstname").input("Testy")
        page.textbox(id="lastname").input("McFakeface")
        page.textbox(id="birthdate").input("01/15/1990")
        # Radios and check boxes are drawn off screen behind a styled label.
        # A click can report ok and change nothing, so check() and then verify.
        page.radio(id="gendermale").check()
        page.radio(id="gendermale").verify(True, prop="Selected")
        page.textbox(id="streetaddress").input("1 Example Street")
        page.combobox(id="country").select("United States")
        page.textbox(id="zipcode").input("12345")
        page.textbox(id="city").input("Faketown")
        page.combobox(id="occupation").select("Employee")
        page.checkbox(id="speeding").check()
        page.checkbox(id="speeding").verify(True, prop="Selected")
        assert_step_complete(page, "enterinsurantdata")
        page.button(id="nextenterproductdata").click()

    with tb.group("Enter Product Data"):
        page.textbox(id="startdate").input(start_date)
        page.combobox(id="insurancesum").select("7.000.000,00")
        page.combobox(id="meritrating").select("Bonus 5")
        page.combobox(id="damageinsurance").select("Full Coverage")
        page.checkbox(id="EuroProtection").check()
        page.checkbox(id="EuroProtection").verify(True, prop="Selected")
        page.combobox(id="courtesycar").select("Yes")
        assert_step_complete(page, "enterproductdata")
        page.button(id="nextselectpriceoption").click()

    with tb.group("Select Price Option"):
        page.radio(id="selectgold").check()
        page.radio(id="selectgold").verify(True, prop="Selected")
        # The site keeps this page's Prev and Next hidden until a price is chosen,
        # then slides them in. Clicking earlier fails as NotSteerable.
        page.button(id="nextsendquote").verify(True, prop="Visible")
        assert_step_complete(page, "selectpriceoption")

    return page


def fill_send_quote(page, phone):
    """Fill every field of the Send Quote step, without sending."""
    page.textbox(id="email").input("testy.mcfakeface@example.com")
    page.textbox(id="phone").input(phone)
    page.textbox(id="username").input("testy_fake")
    page.textbox(id="password").input(Secret.from_env(PASSWORD_ENV))
    page.textbox(id="confirmpassword").input(Secret.from_env(PASSWORD_ENV))
    page.textbox(id="Comments").input("Automated test with fake data")
    page.textbox(id="email").verify("testy.mcfakeface@example.com")


def start_date_in_two_months():
    """The site wants a start date more than one month ahead, so never hard-code it."""
    return (date.today() + timedelta(days=60)).strftime("%m/%d/%Y")


def test_automobile_quote(tb):
    """A visitor requests an Automobile quote with fake data, picks Gold and sends it."""
    start_date = start_date_in_two_months()
    page = fill_quote_up_to_price(tb, start_date)

    with tb.group("Entered values survive going back and forth"):
        page.button(id="preventerproductdata").click()
        page.button(id="nextselectpriceoption").verify(True, prop="Visible")
        page.textbox(id="startdate").verify(start_date)
        page.combobox(id="insurancesum").verify("7.000.000,00")
        page.checkbox(id="EuroProtection").verify(True, prop="Selected")
        page.button(id="nextselectpriceoption").click()
        page.button(id="nextsendquote").verify(True, prop="Visible")
        page.radio(id="selectgold").verify(True, prop="Selected")
        page.button(id="nextsendquote").click()

    with tb.group("Send Quote"):
        # Phone must be 8 to 15 digits; 555-01xx numbers are reserved for fiction.
        fill_send_quote(page, phone="5555550100")
        assert_step_complete(page, "sendquote")
        page.button(id="sendemail").click()

    with tb.group("The quote is confirmed as sent"):
        # Sending shows a progress animation first, so allow more than the default 5 s.
        # The dialog has no id; "visible" is the class the dialog library adds when shown.
        page.element(css=".sweet-alert.visible h2").verify(
            "Sending e-mail success!", timeout=30000
        )
        page.button(text="OK").click()


def test_automobile_quote_rejects_short_phone_number(tb):
    """A visitor enters a 7 digit phone number; the site refuses to send the quote."""
    page = fill_quote_up_to_price(tb, start_date_in_two_months())

    with tb.group("Send Quote with a phone number that is too short"):
        page.button(id="nextsendquote").click()
        fill_send_quote(page, phone="5550100")
        # Exactly one field is wrong, so the failure can only come from the phone.
        page.element(css="#sendquote span").verify("1")
        page.button(id="sendemail").click()

    with tb.group("The quote is refused and the phone field explains why"):
        page.element(css=".sweet-alert.visible h2").verify("Not finished yet...")
        page.button(text="OK").click()
        # The error text has no id; :has() ties it to the phone input's field.
        page.element(css=".field:has(#phone) span.error").verify(
            "Must be a number between 8 and 15 digits"
        )
