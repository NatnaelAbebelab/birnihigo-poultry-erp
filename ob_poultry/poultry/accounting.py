"""Stock and accounting entries behind the poultry documents.

Every function is a no-op when Poultry Settings has no Company, so a site that hasn't configured
accounting keeps working as a purely operational system.

- Processing lot approved  -> Material Receipt of meat products into each cold room's warehouse.
- Input issue approved     -> Material Issue from the store, charged to "Outgrower Inputs Recoverable".
- Settlement approved      -> Journal Entry: Dr growing charges, Cr inputs recoverable, Cr the outgrower (Supplier).
- Record Payment           -> Payment Entry against that Journal Entry; settlement payment status follows it.
"""

import frappe
from frappe import _
from frappe.utils import flt


def settings():
	return frappe.get_cached_doc("Poultry Settings")


def configured_company():
	return frappe.db.get_single_value("Poultry Settings", "company")


def cancel_linked(doctype, name):
	if name and frappe.db.get_value(doctype, name, "docstatus") == 1:
		frappe.get_doc(doctype, name).cancel()


# --------------------------------------------------------------------------- processing
def receive_processing_outputs(lot):
	company = configured_company()
	if not company:
		return None
	item_map = {row.product: row for row in settings().product_items}
	items, skipped = [], []
	for row in lot.outputs:
		mapped = item_map.get(row.product)
		warehouse = row.storage and frappe.db.get_value("Poultry Cold Room", row.storage, "warehouse")
		if not mapped or not warehouse or flt(row.quantity_kg) <= 0:
			if row.storage:
				skipped.append(row.product)
			continue
		rate = flt(mapped.valuation_rate)
		items.append(
			{
				"item_code": mapped.item,
				"qty": flt(row.quantity_kg),
				"t_warehouse": warehouse,
				"basic_rate": rate,
				"set_basic_rate_manually": 1,
				"allow_zero_valuation_rate": 0 if rate else 1,
			}
		)
	if skipped:
		frappe.msgprint(
			_(
				"Not received into stock (no item mapped in Poultry Settings or no cold-room warehouse): {0}"
			).format(", ".join(skipped)),
			indicator="orange",
		)
	if not items:
		return None
	se = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"purpose": "Material Receipt",
			"company": company,
			"posting_date": lot.processing_date,
			"set_posting_time": 1,
			"remarks": _("Processing lot {0} ({1})").format(lot.lot_number, lot.name),
			"items": items,
		}
	)
	se.insert(ignore_permissions=True)
	se.submit()
	return se.name


# --------------------------------------------------------------------------- BIOS inputs
def default_input_item_and_store(input_type):
	s = settings()
	if input_type == "Day-old Chicks":
		return s.day_old_chick_item, s.chick_warehouse
	if input_type in ("Feed", "Vaccine & Medicine", "Equipment"):
		return None, s.bios_warehouse
	return None, None


@frappe.whitelist()
def get_input_defaults(input_type: str, uom: str | None = None):
	"""Default item, store and rate for an input type (readable by Outgrower Officers, who can't open Settings)."""
	frappe.has_permission("Poultry Outgrower Input Issue", "create", throw=True)
	item, store = default_input_item_and_store(input_type)
	rate = flt(frappe.db.get_value("Item", item, "valuation_rate")) if item else 0
	return {"item": item, "source_warehouse": store, "rate": rate * (25 if uom == "Bag (25 kg)" else 1)}


def issue_outgrower_input(issue):
	company = configured_company()
	if not company or not issue.item:
		return None
	if not issue.source_warehouse:
		frappe.throw(_("Set Issue From Warehouse for item {0}").format(issue.item))
	recoverable = settings().input_recovery_account
	if issue.recoverable and not recoverable:
		frappe.throw(_("Set the Outgrower Inputs Recoverable Account in Poultry Settings"))
	row = {"item_code": issue.item, "qty": flt(issue.quantity), "s_warehouse": issue.source_warehouse}
	stock_uom = frappe.db.get_value("Item", issue.item, "stock_uom")
	if issue.uom == "Bag (25 kg)" and stock_uom == "Kg":
		row["qty"] = flt(issue.quantity) * 25
	if issue.recoverable:
		row["expense_account"] = recoverable
	se = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Issue",
			"purpose": "Material Issue",
			"company": company,
			"posting_date": issue.issue_date,
			"set_posting_time": 1,
			"remarks": _("BIOS input issue {0} to {1}").format(issue.name, issue.farmer),
			"items": [row],
		}
	)
	se.insert(ignore_permissions=True)
	se.submit()
	return se.name


# --------------------------------------------------------------------------- settlements
def make_settlement_journal(settlement):
	company = configured_company()
	if not company:
		return None
	s = settings()
	if not s.growing_charge_account or (settlement.input_deductions and not s.input_recovery_account):
		frappe.throw(
			_("Set the BIOS accounts in Poultry Settings (Defaults tab) before approving settlements")
		)
	supplier = frappe.db.get_value("Poultry Farmer", settlement.farmer, "supplier")
	if not supplier:
		frappe.get_doc("Poultry Farmer", settlement.farmer).sync_supplier()
		supplier = frappe.db.get_value("Poultry Farmer", settlement.farmer, "supplier")

	from erpnext.accounts.party import get_party_account

	payable = get_party_account("Supplier", supplier, company)
	cost_center = frappe.get_cached_value("Company", company, "cost_center")
	gross = flt(settlement.growing_charge) + flt(settlement.performance_bonus)
	net = flt(settlement.net_payable)
	accounts = [
		{
			"account": s.growing_charge_account,
			"debit_in_account_currency": gross,
			"cost_center": cost_center,
			"user_remark": _("Growing charge + bonus"),
		}
	]
	if flt(settlement.input_deductions):
		accounts.append(
			{
				"account": s.input_recovery_account,
				"credit_in_account_currency": flt(settlement.input_deductions),
				"cost_center": cost_center,
				"user_remark": _("Inputs recovered"),
			}
		)
	party = {"account": payable, "party_type": "Supplier", "party": supplier, "cost_center": cost_center}
	party["credit_in_account_currency" if net >= 0 else "debit_in_account_currency"] = abs(net)
	accounts.append(party)
	je = frappe.get_doc(
		{
			"doctype": "Journal Entry",
			"voucher_type": "Journal Entry",
			"company": company,
			"posting_date": settlement.settlement_date,
			"user_remark": _("BIOS settlement {0}: flock {1}, outgrower {2}").format(
				settlement.name, settlement.poultry_batch, settlement.farmer
			),
			"accounts": [
				a
				for a in accounts
				if a.get("debit_in_account_currency") or a.get("credit_in_account_currency")
			],
		}
	)
	je.insert(ignore_permissions=True)
	je.submit()
	return je.name


@frappe.whitelist()
def make_settlement_payment(settlement: str):
	"""Return an unsaved Payment Entry paying the outgrower what the settlement still owes."""
	doc = frappe.get_doc("Poultry Outgrower Settlement", settlement)
	doc.check_permission("read")
	frappe.has_permission("Payment Entry", "create", throw=True)
	if doc.docstatus != 1 or not doc.journal_entry:
		frappe.throw(
			_("Settlement {0} must be approved (with its Journal Entry) before payment").format(doc.name)
		)
	outstanding = flt(doc.net_payable) - flt(doc.paid_amount)
	if outstanding <= 0:
		frappe.throw(_("Settlement {0} is already fully paid").format(doc.name))
	company = frappe.db.get_value("Journal Entry", doc.journal_entry, "company")
	supplier = frappe.db.get_value("Poultry Farmer", doc.farmer, "supplier")
	from erpnext.accounts.party import get_party_account

	paid_from = frappe.get_cached_value(
		"Company", company, "default_bank_account"
	) or frappe.get_cached_value("Company", company, "default_cash_account")
	pe = frappe.new_doc("Payment Entry")
	pe.update(
		{
			"payment_type": "Pay",
			"company": company,
			"posting_date": frappe.utils.today(),
			"party_type": "Supplier",
			"party": supplier,
			"paid_to": get_party_account("Supplier", supplier, company),
			"paid_from": paid_from,
			"paid_amount": outstanding,
			"received_amount": outstanding,
			"reference_no": doc.name,
			"reference_date": frappe.utils.today(),
			"remarks": _("BIOS settlement {0} via {1}").format(doc.name, doc.payment_method or _("payment")),
		}
	)
	pe.append(
		"references",
		{
			"reference_doctype": "Journal Entry",
			"reference_name": doc.journal_entry,
			"allocated_amount": outstanding,
		},
	)
	pe.setup_party_account_field()
	pe.set_missing_values()
	return pe


def update_settlement_payment(payment_entry, method=None):
	"""doc_events hook on Payment Entry submit/cancel."""
	journals = {r.reference_name for r in payment_entry.references if r.reference_doctype == "Journal Entry"}
	for je in journals:
		for name in frappe.get_all(
			"Poultry Outgrower Settlement", filters={"journal_entry": je, "docstatus": 1}, pluck="name"
		):
			refresh_payment_status(name)


def refresh_payment_status(settlement_name):
	doc = frappe.get_doc("Poultry Outgrower Settlement", settlement_name)
	paid = flt(
		frappe.db.sql(
			"""select sum(r.allocated_amount) from `tabPayment Entry Reference` r
		join `tabPayment Entry` p on p.name = r.parent
		where r.reference_doctype='Journal Entry' and r.reference_name=%s and p.docstatus=1""",
			doc.journal_entry,
		)[0][0]
	)
	net = flt(doc.net_payable)
	status = "Paid" if net > 0 and paid >= net - 0.01 else ("Partly Paid" if paid > 0 else "Unpaid")
	doc.db_set({"paid_amount": paid, "payment_status": status}, update_modified=False)
