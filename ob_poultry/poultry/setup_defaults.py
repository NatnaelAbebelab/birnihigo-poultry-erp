"""Configuration helpers behind Poultry Settings: default masters and approval workflows.

Both are idempotent: running them again fills in whatever is missing and leaves existing records alone
(workflows are regenerated from the approval matrix, so editing the matrix and re-applying is how
approvers are changed).
"""

import frappe
from frappe import _

APPROVER_ROLES = ("Quality Manager", "BIOS Manager")

DEFAULT_PRODUCTS = [
	# product, item code, item name, standard ETB/kg (illustrative)
	("Whole Bird - Fresh", "POULTRY-WB-FRESH", "Whole Chicken - Fresh", 420),
	("Whole Bird - Frozen", "POULTRY-WB-FROZEN", "Whole Chicken - Frozen", 400),
	("Breast Fillet", "POULTRY-BREAST", "Chicken Breast Fillet", 620),
	("Leg Quarter", "POULTRY-LEG", "Chicken Leg Quarter", 450),
	("Wings", "POULTRY-WINGS", "Chicken Wings", 380),
	("Giblets", "POULTRY-GIBLETS", "Chicken Giblets", 180),
	("Offal (to Rendering)", "POULTRY-OFFAL", "Poultry Offal (rendering)", 0),
	("Feathers (to Rendering)", "POULTRY-FEATHERS", "Poultry Feathers (rendering)", 0),
	("Blood (to Rendering)", "POULTRY-BLOOD", "Poultry Blood (rendering)", 0),
]

# document type -> (preparer role, [(state, approver role), ...])
DEFAULT_APPROVALS = {
	"Poultry Processing Batch": ("Processing Supervisor", [("Pending QA Review", "Quality Manager")]),
	"Poultry Outgrower Input Issue": ("Outgrower Officer", [("Pending Store Approval", "Stock Manager")]),
	"Poultry Outgrower Settlement": (
		"Outgrower Officer",
		[("Pending BIOS Manager Review", "BIOS Manager"), ("Pending Finance Approval", "Accounts Manager")],
	),
}

RESERVED_STATES = ("Draft", "Approved", "Rejected", "Cancelled")


# --------------------------------------------------------------------------- default masters
def create_default_masters(settings=None):
	"""Create roles, supplier group, items, warehouses and accounts referenced by Poultry Settings."""
	settings = settings or frappe.get_single("Poultry Settings")
	company = settings.company or frappe.defaults.get_global_default("company")
	if not company:
		frappe.throw(_("Set a Company in Poultry Settings first"))
	settings.company = company
	abbr = frappe.get_cached_value("Company", company, "abbr")
	created = []

	for role in APPROVER_ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)
			created.append(f"Role {role}")

	if not frappe.db.exists("Supplier Group", "BIOS Outgrowers"):
		frappe.get_doc(
			{
				"doctype": "Supplier Group",
				"supplier_group_name": "BIOS Outgrowers",
				"parent_supplier_group": "All Supplier Groups",
			}
		).insert(ignore_permissions=True)
		created.append("Supplier Group BIOS Outgrowers")
	settings.outgrower_supplier_group = settings.outgrower_supplier_group or "BIOS Outgrowers"

	group = ensure_item_group("Poultry Products")
	chick_group = ensure_item_group("Live Birds")
	if not settings.day_old_chick_item:
		settings.day_old_chick_item = ensure_item(
			"POULTRY-DOC", "Day-old Chick (Cobb 500)", chick_group, "Nos", 110, created
		)
	existing = {row.product for row in settings.product_items}
	for product, code, name, rate in DEFAULT_PRODUCTS:
		if product in existing:
			continue
		ensure_item(code, name, group, "Kg", rate, created)
		settings.append("product_items", {"product": product, "item": code, "valuation_rate": rate})

	parent_wh = frappe.db.get_value(
		"Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ["in", ["", None]]}
	)
	for field, wh_name in (
		("default_feed_warehouse", "Feed Store"),
		("bios_warehouse", "BIOS Outgrower Inputs"),
		("chick_warehouse", "Hatchery Chick Store"),
	):
		if not settings.get(field):
			settings.set(field, ensure_warehouse(wh_name, company, parent_wh, created))

	if not settings.growing_charge_account:
		settings.growing_charge_account = ensure_account(
			"Outgrower Growing Charges",
			company,
			abbr,
			root_type="Expense",
			account_type="Expense Account",
			created=created,
		)
	if not settings.input_recovery_account:
		settings.input_recovery_account = ensure_account(
			"Outgrower Inputs Recoverable", company, abbr, root_type="Asset", account_type="", created=created
		)

	if not settings.approval_documents:
		load_default_approval_matrix(settings)
	settings.save(ignore_permissions=True)
	created += ensure_role_read_access()
	return created


# Roles that prepare poultry documents need to read the ERPNext masters those forms link to.
ROLE_READ_ACCESS = {
	"Outgrower Officer": (
		"Item",
		"Warehouse",
		"Supplier",
		"Poultry Shed",
		"Poultry Breed",
		"Poultry Growing Charge Scheme",
		"Poultry Processing Batch",
	),
	"BIOS Manager": (
		"Item",
		"Warehouse",
		"Supplier",
		"Poultry Farmer",
		"Poultry Batch",
		"Poultry Growing Charge Scheme",
		"Poultry Outgrower Input Issue",
		"Poultry Outgrower Settlement",
	),
	"Processing Supervisor": ("Poultry Batch", "Poultry Farmer", "Poultry Shed", "Poultry Site"),
	"Quality Manager": (
		"Poultry Processing Batch",
		"Poultry Batch",
		"Poultry Farmer",
		"Poultry Shed",
		"Poultry Site",
		"Poultry Cold Room",
	),
	"Accounts Manager": (
		"Poultry Outgrower Settlement",
		"Poultry Batch",
		"Poultry Farmer",
		"Poultry Growing Charge Scheme",
	),
	"Stock Manager": ("Poultry Outgrower Input Issue", "Poultry Farmer", "Poultry Batch"),
}

# Approvers must be able to write (to move the workflow) and submit the documents they approve.
ROLE_APPROVE_ACCESS = {
	"Quality Manager": ("Poultry Processing Batch",),
	"BIOS Manager": ("Poultry Outgrower Settlement", "Poultry Outgrower Input Issue"),
	"Accounts Manager": ("Poultry Outgrower Settlement",),
	"Stock Manager": ("Poultry Outgrower Input Issue",),
}


def ensure_role_read_access():
	from frappe.permissions import add_permission, update_permission_property

	added = []
	for role, doctypes in ROLE_READ_ACCESS.items():
		if not frappe.db.exists("Role", role):
			continue
		for doctype in doctypes:
			if not has_perm_row(doctype, role):
				add_permission(doctype, role, 0)
				added.append(f"Read access: {role} on {doctype}")
	for role, doctypes in ROLE_APPROVE_ACCESS.items():
		if not frappe.db.exists("Role", role):
			continue
		for doctype in doctypes:
			if not has_perm_row(doctype, role):
				add_permission(doctype, role, 0)
			for ptype in ("read", "write", "submit", "cancel", "report", "print"):
				update_permission_property(doctype, role, 0, ptype, 1, validate=False)
	frappe.clear_cache()
	return added


def has_perm_row(doctype, role):
	if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
		return True
	if frappe.db.exists("Custom DocPerm", {"parent": doctype}):
		return False  # custom perms replace standard ones once any exist
	return bool(frappe.db.exists("DocPerm", {"parent": doctype, "role": role, "permlevel": 0}))


def ensure_item_group(name):
	if not frappe.db.exists("Item Group", name):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": name, "parent_item_group": "All Item Groups"}
		).insert(ignore_permissions=True)
	return name


def ensure_item(code, name, group, uom, rate, created):
	if not frappe.db.exists("Item", code):
		if not frappe.db.exists("UOM", uom):
			frappe.get_doc({"doctype": "UOM", "uom_name": uom}).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": name,
				"item_group": group,
				"stock_uom": uom,
				"is_stock_item": 1,
				"valuation_rate": rate,
				"standard_rate": rate,
			}
		).insert(ignore_permissions=True)
		created.append(f"Item {code}")
	return code


def ensure_warehouse(name, company, parent, created):
	abbr = frappe.get_cached_value("Company", company, "abbr")
	full = f"{name} - {abbr}"
	if not frappe.db.exists("Warehouse", full):
		frappe.get_doc(
			{"doctype": "Warehouse", "warehouse_name": name, "company": company, "parent_warehouse": parent}
		).insert(ignore_permissions=True)
		created.append(f"Warehouse {full}")
	return full


def ensure_account(name, company, abbr, root_type, account_type, created):
	full = f"{name} - {abbr}"
	if frappe.db.exists("Account", full):
		return full
	parent = None
	preferred = {
		"Expense": ["Direct Expenses", "Expenses"],
		"Asset": ["Current Assets", "Loans and Advances (Assets)"],
	}
	for candidate in preferred.get(root_type, []):
		parent = frappe.db.get_value(
			"Account", {"company": company, "is_group": 1, "account_name": candidate}
		)
		if parent:
			break
	parent = parent or frappe.db.get_value(
		"Account", {"company": company, "is_group": 1, "root_type": root_type}, order_by="lft desc"
	)
	frappe.get_doc(
		{
			"doctype": "Account",
			"account_name": name,
			"company": company,
			"parent_account": parent,
			"root_type": root_type,
			"account_type": account_type,
			"is_group": 0,
		}
	).insert(ignore_permissions=True)
	created.append(f"Account {full}")
	return full


def load_default_approval_matrix(settings):
	settings.set("approval_documents", [])
	settings.set("approval_steps", [])
	for doctype, (preparer, steps) in DEFAULT_APPROVALS.items():
		settings.append(
			"approval_documents",
			{"document_type": doctype, "enabled": 1, "preparer_role": preparer, "allow_self_approval": 1},
		)
		for i, (state, role) in enumerate(steps, start=1):
			settings.append(
				"approval_steps", {"document_type": doctype, "step": i, "state": state, "approver_role": role}
			)


# --------------------------------------------------------------------------- approval workflows
def workflow_name(doctype):
	return f"{doctype} Approval"


def validate_approval_matrix(settings):
	docs = {}
	for row in settings.approval_documents:
		if row.document_type in docs:
			frappe.throw(
				_("{0} is listed twice under Documents Requiring Approval").format(row.document_type)
			)
		docs[row.document_type] = row
	steps_by_doc = {}
	for row in settings.approval_steps:
		if row.document_type not in docs:
			frappe.throw(
				_("Approval step {0} is for {1}, which is not in Documents Requiring Approval").format(
					row.idx, row.document_type
				)
			)
		if row.state.strip() in RESERVED_STATES:
			frappe.throw(
				_("Row {0}: '{1}' is a reserved state name; use something like 'Pending QA Review'").format(
					row.idx, row.state
				)
			)
		steps_by_doc.setdefault(row.document_type, []).append(row)
	for doctype, row in docs.items():
		steps = steps_by_doc.get(doctype, [])
		if row.enabled and not steps:
			frappe.throw(_("Add at least one approval step for {0}").format(doctype))
		if len({s.step for s in steps}) != len(steps):
			frappe.throw(_("Step numbers for {0} must be unique").format(doctype))
		if len({s.state.strip() for s in steps}) != len(steps):
			frappe.throw(_("Waiting states for {0} must be unique").format(doctype))


def apply_approval_workflows(settings=None):
	"""(Re)build one Frappe Workflow per document in the approval matrix. Disabled documents are deactivated."""
	settings = settings or frappe.get_single("Poultry Settings")
	validate_approval_matrix(settings)
	result = []
	for row in settings.approval_documents:
		steps = sorted(
			(s for s in settings.approval_steps if s.document_type == row.document_type), key=lambda s: s.step
		)
		name = workflow_name(row.document_type)
		if not row.enabled:
			if frappe.db.exists("Workflow", name):
				frappe.db.set_value("Workflow", name, "is_active", 0)
				result.append(_("{0}: disabled").format(row.document_type))
			continue
		build_workflow(row, steps)
		result.append(" → ".join(["Draft", *[f"{s.state} ({s.approver_role})" for s in steps], "Approved"]))
	frappe.clear_cache()
	return result


def build_workflow(doc_row, steps):
	preparer = doc_row.preparer_role
	self_ok = 1 if doc_row.allow_self_approval else 0
	last_role = steps[-1].approver_role
	states = [("Draft", 0, preparer, "Warning")]
	states += [(s.state.strip(), 0, s.approver_role, "Primary") for s in steps]
	states += [
		("Approved", 1, last_role, "Success"),
		("Rejected", 0, preparer, "Danger"),
		("Cancelled", 2, last_role, None),
	]

	transitions = [("Draft", "Submit for Approval", steps[0].state.strip(), preparer)]
	for i, s in enumerate(steps):
		nxt = steps[i + 1].state.strip() if i + 1 < len(steps) else "Approved"
		transitions.append((s.state.strip(), "Approve", nxt, s.approver_role))
		transitions.append((s.state.strip(), "Reject", "Rejected", s.approver_role))
	transitions.append(("Rejected", "Revise", "Draft", preparer))
	transitions.append(("Approved", "Cancel", "Cancelled", last_role))

	for state, _status, _role, style in states:
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc(
				{"doctype": "Workflow State", "workflow_state_name": state, "style": style or ""}
			).insert(ignore_permissions=True)
	for action in {t[1] for t in transitions}:
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)

	name = workflow_name(doc_row.document_type)
	wf = (
		frappe.get_doc("Workflow", name) if frappe.db.exists("Workflow", name) else frappe.new_doc("Workflow")
	)
	wf.update(
		{
			"workflow_name": name,
			"document_type": doc_row.document_type,
			"workflow_state_field": "workflow_state",
			"is_active": 1,
			"send_email_alert": 0,
			"override_status": 0,
		}
	)
	wf.set("states", [{"state": s, "doc_status": str(d), "allow_edit": r} for s, d, r, _st in states])
	wf.set(
		"transitions",
		[
			{"state": a, "action": act, "next_state": b, "allowed": r, "allow_self_approval": self_ok}
			for a, act, b, r in transitions
		],
	)
	wf.save(ignore_permissions=True)
	backfill_workflow_state(doc_row.document_type)
	return wf


def backfill_workflow_state(doctype):
	"""Existing records get a state that matches their docstatus, so old data shows sensibly."""
	if not frappe.db.has_column(doctype, "workflow_state"):
		return
	for docstatus, state in ((0, "Draft"), (1, "Approved"), (2, "Cancelled")):
		frappe.db.sql(
			f"update `tab{doctype}` set workflow_state=%s where docstatus=%s and ifnull(workflow_state, '')=''",
			(state, docstatus),
		)


def deactivate_approval_workflows():
	for doctype in DEFAULT_APPROVALS:
		name = workflow_name(doctype)
		if frappe.db.exists("Workflow", name):
			frappe.db.set_value("Workflow", name, "is_active", 0)
	frappe.clear_cache()
