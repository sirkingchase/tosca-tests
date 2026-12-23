"""Salesforce: the Record Id field on the Lead Details tab (user story criteria UI1 to UI7).

Settings come from environment variables: SF_URL, SF_USERNAME, SF_PASSWORD.
Locally they are read from a .env file that Git ignores; in Tosca Cloud set them
as parameters (SF_PASSWORD with the Password type). Nothing secret is stored here.
"""

import json
import os
import re
import time
from pathlib import Path

import pytest

# Must run before tricentis_automation is imported: the SDK copies the environment then.
_env = Path(__file__).with_name(".env")
if _env.exists():
    for _line in _env.read_text().splitlines():
        _key, _sep, _value = _line.partition("=")
        if _sep and not _key.startswith("#"):
            os.environ.setdefault(_key.strip(), _value.strip())

from tricentis_automation import Secret  # noqa: E402
from tricentis_automation.salesforce import Salesforce  # noqa: E402

# Test data from the user story: one test run per row.
LEADS = [
    ("z7rtbtuzctm71cnbyp831r38y@tstmail.link", "00Q6g00000QKFSH"),
    ("b@u.com", "00Q6g00000ax7EY"),
]
UNKNOWN_EMAIL = "does.not.exist@example.com"

# Lightning nests its fields in shadow roots that a CSS locator cannot cross,
# so layout, tooltip and edit-mode checks walk those roots in the page.
DOM = r"""
function all(sel){const out=[];const walk=r=>{out.push(...r.querySelectorAll(sel));
  r.querySelectorAll('*').forEach(e=>e.shadowRoot&&walk(e.shadowRoot))};walk(document);return out}
function text(n){if(n.nodeType==3)return n.textContent;let t=n.shadowRoot?text(n.shadowRoot):'';
  n.childNodes.forEach(c=>{if(c.nodeName!='STYLE')t+=text(c)});return t}
const shown=e=>e.getClientRects().length>0;
"""


class LeadNotFound(AssertionError):
    pass


def wait_until(check, message, seconds=30):
    deadline = time.time() + seconds
    while True:
        result = check()
        if result:
            return result
        assert time.time() < deadline, message
        time.sleep(1)


def run_js(tb, script):
    return tb.web.page().javascript(DOM + script)


def sign_in(tb):
    sf = Salesforce(tb)
    sf.login(os.environ["SF_USERNAME"], Secret.from_env("SF_PASSWORD"), url=os.environ["SF_URL"])
    sf.wait_ready()
    return sf


def rows_with_email(table, email):
    """1-based numbers of the table rows whose Email column is exactly this email."""
    column = list(table.headers()).index("Email")
    return [n for n, row in enumerate(table.items(limit=50).rows, start=1) if row[column] == email]


def search_globally(tb, sf, email):
    """Open the matching Lead from global search. False when search reports no such Lead."""
    sf.global_search(email)
    sf.wait_ready()

    def outcome():
        no_matches = run_js(tb, "return all('*').some(e=>shown(e)&&/find any matches/.test("
                                "e.childElementCount<3?e.textContent:''))")
        if str(no_matches).lower() == "true":
            return "none"
        try:
            found = rows_with_email(sf.table("Leads"), email)
        except Exception:  # the results table has not appeared yet
            return None
        return ("found", found[0]) if found else "none"

    result = wait_until(outcome, f"Global search for {email} showed neither results nor 'no matches'")
    if result == "none":
        return False
    sf.table("Leads").open(result[1])
    return True


def search_list_views(sf, email):
    """Fallback for a new Lead that global search has not indexed yet.

    This org has no 'All Leads' list view, so only these two views are searched.
    """
    for view in ("Today's Leads", "Recently Viewed Leads"):
        sf.open_object("Leads")
        sf.wait_ready()
        sf.table().switch_list_view(view)
        sf.control("Search this list...").set(email)
        sf.control("Search this list...").press("Enter")
        sf.wait_ready()
        if sf.table().count():
            found = rows_with_email(sf.table(), email)
            if found:
                sf.table().open(found[0])
                return True
    return False


def open_lead_by_email(tb, sf, email):
    if not (search_globally(tb, sf, email) or search_list_views(sf, email)):
        raise LeadNotFound(f"No Lead found with email {email}; no record was opened.")
    open_details(tb, sf)


def open_details(tb, sf):
    wait_until(lambda: "/r/Lead/" in tb.web.url(), "The Lead record page did not open")
    sf.wait_ready()
    sf.tab("Details").open()
    sf.wait_ready()


def id_from_url(tb):
    return re.search(r"/r/Lead/(\w{15,18})/view", tb.web.url()).group(1)[:15]


def check_placement(tb):
    """Record Id sits in the left column, below My Custom Text Field and above Gender."""
    items = json.loads(run_js(tb, """
        return JSON.stringify(all('records-record-layout-item')
          .filter(e=>shown(e)&&e.getAttribute('field-label')&&!e.closest('.slds-modal'))
          .map(e=>{const r=e.getBoundingClientRect();
            return [e.getAttribute('field-label'),Math.round(r.x),Math.round(r.y)]}))"""))
    left_edge = min(x for _, x, _ in items)
    left_column = [label for label, x, _ in sorted(items, key=lambda i: i[2]) if x == left_edge]
    at = left_column.index("Record Id")
    assert left_column[at - 1 : at + 2] == ["My Custom Text Field", "Record Id", "Gender"], left_column


def check_help_text(tb):
    """The info icon next to Record Id shows the help text on hover.

    TBox hover() fails on this icon with 'stale element reference', so the mouse-over
    events are raised in the page. A physical mouse hover is therefore not covered.
    """
    bubbles = "return all('lightning-primitive-bubble').map(b=>text(b).trim()).filter(Boolean).join('|')"
    assert run_js(tb, bubbles) == "", "A tooltip was already showing before the hover"
    hovered = run_js(tb, """
        const icons=all('button[aria-description="Record Id"]').filter(shown);
        if(icons.length!=1) return icons.length;
        icons[0].dispatchEvent(new MouseEvent('mouseover',{bubbles:true,composed:true}));
        icons[0].dispatchEvent(new MouseEvent('mouseenter',{composed:true}));
        return 1""")
    assert str(hovered) == "1", f"Expected one info icon for Record Id, found {hovered}"
    wait_until(lambda: run_js(tb, bubbles) == "Record Id", "Help text 'Record Id' did not appear", 10)


def check_read_only(tb, sf):
    """No edit pencil, and no input for Record Id after clicking Edit."""
    # The neighbouring field proves that pencils and inputs would be detected.
    assert sf.control("Edit My Custom Text Field").exists()
    assert not sf.control("Edit Record Id").exists()
    sf.action("Edit").click()
    sf.wait_ready()

    def inputs_in_edit_form():
        counts = json.loads(run_js(tb, """
            const result={};
            all('records-record-layout-item').filter(e=>shown(e)&&e.closest('.slds-modal')).forEach(e=>{
              let n=0;const walk=r=>r.querySelectorAll('*').forEach(x=>{
                if(x.matches('input,textarea,select,button[role=combobox]'))n++;
                if(x.shadowRoot)walk(x.shadowRoot)});
              walk(e);if(e.shadowRoot)walk(e.shadowRoot);
              result[e.getAttribute('field-label')]=n});
            return JSON.stringify(result)"""))
        return counts if {"Record Id", "My Custom Text Field"} <= counts.keys() else None

    counts = wait_until(inputs_in_edit_form, "The edit form did not show both fields")
    assert counts["My Custom Text Field"] > 0
    assert counts["Record Id"] == 0, "Record Id is editable"
    sf.dialog().click("Cancel")
    sf.wait_ready()


@pytest.mark.parametrize("email, expected_id", LEADS, ids=["lead-row-1", "lead-row-2"])
def test_lead_shows_record_id(tb, email, expected_id):
    """A Sales user finds a Lead by email and checks its read-only Record Id."""
    with tb.group("Sign in to Salesforce"):
        sf = sign_in(tb)

    with tb.group("Find the Lead by email and open its Details tab"):
        open_lead_by_email(tb, sf, email)

    with tb.group("Email and Record Id match the test data"):
        assert sf.field("Email").read() == email
        record_id = sf.field("Record Id").read()
        assert record_id == expected_id

    with tb.group("Record Id matches the first fifteen characters in the address bar"):
        assert record_id == id_from_url(tb)

    with tb.group("Record Id is below My Custom Text Field in the left column"):
        check_placement(tb)

    with tb.group("The info icon shows the help text"):
        check_help_text(tb)

    with tb.group("Record Id is read only"):
        check_read_only(tb, sf)


def test_unknown_email_opens_no_lead(tb):
    """Searching for an email that does not exist reports a clear failure and opens nothing."""
    with tb.group("Sign in to Salesforce"):
        sf = sign_in(tb)

    with tb.group("Searching for an unknown email finds no Lead"):
        with pytest.raises(LeadNotFound, match=re.escape(f"No Lead found with email {UNKNOWN_EMAIL}")):
            open_lead_by_email(tb, sf, UNKNOWN_EMAIL)
        assert "/r/Lead/" not in tb.web.url()


def test_new_lead_gets_record_id(tb):
    """A new Lead shows its Record Id as soon as it is saved.

    Creates one Lead per run, named AutoTest and a timestamp. It is not deleted.
    """
    last_name = f"AutoTest {time.strftime('%Y%m%d-%H%M%S')}"

    with tb.group("Sign in to Salesforce"):
        sf = sign_in(tb)

    with tb.group("Create and save a new Lead"):
        sf.open_object("Leads")
        sf.wait_ready()
        sf.action("New").click()
        sf.wait_ready()
        sf.field("Name").fill_compound({"lastName": last_name})
        sf.field("Company").set("Fake Test Company")
        sf.save()

    with tb.group("The new Lead shows its own Record Id"):
        open_details(tb, sf)
        record_id = sf.field("Record Id").read()
        assert len(record_id) == 15
        assert record_id == id_from_url(tb)
