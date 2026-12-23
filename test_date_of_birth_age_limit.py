"""Coded UI test: the minimum age on the Automobile quote's Date of Birth field."""

from datetime import date, timedelta

SITE = "https://sampleapp.tricentis.com/101/"
AGE_ERROR = "You must be between 18 and 70 years of age"


def eighteen_years_ago():
    """The latest birth date the site still accepts today."""
    today = date.today()
    try:
        return today.replace(year=today.year - 18)
    except ValueError:  # 29 February: the site's own date arithmetic rolls to 1 March
        return date(today.year - 18, 3, 1)


def test_date_of_birth_minimum_age(tb):
    """Date of Birth accepts exactly 18 years old and rejects one day younger."""
    oldest_minor = (eighteen_years_ago() + timedelta(days=1)).strftime("%m/%d/%Y")
    just_adult = eighteen_years_ago().strftime("%m/%d/%Y")

    with tb.group("Open the home page with all four insurance options"):
        tb.open(SITE)
        page = tb.web.page()
        for vehicle in ("automobile", "truck", "motorcycle", "camper"):
            page.link(id=f"nav_{vehicle}").verify(True, prop="Visible")

    with tb.group("Complete Enter Vehicle Data and go to Enter Insurant Data"):
        page.link(id="nav_automobile").click()
        page.combobox(id="make").select("Audi")
        page.textbox(id="engineperformance").input("100")
        page.textbox(id="dateofmanufacture").input("01/15/2020")
        page.combobox(id="numberofseats").select("5")
        page.combobox(id="fuel").select("Petrol")
        page.textbox(id="listprice").input("25000")
        page.textbox(id="licenseplatenumber").input("FAKE123")
        page.textbox(id="annualmileage").input("12000")
        page.element(css="#entervehicledata span").verify("0")
        page.button(id="nextenterinsurantdata").click()
        page.textbox(id="birthdate").verify(True, prop="Visible")
        # The step menu counts missing or invalid required fields; all 7 are empty.
        page.element(css="#enterinsurantdata span").verify("7")

    # The error text and counter have no id of their own, hence the CSS selectors.
    error = page.element(css=".field:has(#birthdate) span.error")

    with tb.group("A birth date exactly eighteen years ago is accepted"):
        page.textbox(id="birthdate").input(just_adult, then="TAB")
        page.textbox(id="birthdate").verify(just_adult)
        # A hidden error alone would also pass before validation ran, so the
        # counter dropping from 7 to 6 proves the date was checked and accepted.
        page.element(css="#enterinsurantdata span").verify("6")
        # The site shows a field's error only while that field has focus, so go
        # back into it; otherwise "no error visible" would prove nothing.
        page.textbox(id="birthdate").click()
        error.verify(False, prop="Visible")

    with tb.group("A birth date one day short of eighteen years is rejected"):
        page.textbox(id="birthdate").input(oldest_minor, then="TAB")
        page.element(css="#enterinsurantdata span").verify("7")
        page.textbox(id="birthdate").click()
        error.verify(True, prop="Visible")
        error.verify(AGE_ERROR)
