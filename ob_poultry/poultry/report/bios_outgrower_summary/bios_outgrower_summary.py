"""One row per outgrower: profile, flocks placed, performance, inputs issued and net settled."""

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = get_data(filters)
	return get_columns(), data, None, get_chart(data), get_summary(data)


def get_columns():
	return [
		{
			"label": _("Outgrower"),
			"fieldname": "farmer",
			"fieldtype": "Link",
			"options": "Poultry Farmer",
			"width": 130,
		},
		{"label": _("Name"), "fieldname": "farmer_name", "fieldtype": "Data", "width": 160},
		{"label": _("Gender"), "fieldname": "gender", "fieldtype": "Data", "width": 80},
		{"label": _("Youth"), "fieldname": "is_youth", "fieldtype": "Check", "width": 60},
		{"label": _("Cohort"), "fieldname": "cohort", "fieldtype": "Data", "width": 110},
		{
			"label": _("Cluster"),
			"fieldname": "site",
			"fieldtype": "Link",
			"options": "Poultry Site",
			"width": 130,
		},
		{"label": _("Flocks"), "fieldname": "flocks", "fieldtype": "Int", "width": 70},
		{"label": _("Birds Placed"), "fieldname": "birds_placed", "fieldtype": "Int", "width": 100},
		{"label": _("Mortality %"), "fieldname": "mortality_pct", "fieldtype": "Percent", "width": 95},
		{"label": _("Avg FCR"), "fieldname": "avg_fcr", "fieldtype": "Float", "precision": 3, "width": 80},
		{"label": _("Inputs Issued"), "fieldname": "inputs_issued", "fieldtype": "Currency", "width": 120},
		{"label": _("Growing Charge"), "fieldname": "growing_charge", "fieldtype": "Currency", "width": 120},
		{"label": _("Bonus"), "fieldname": "bonus", "fieldtype": "Currency", "width": 100},
		{"label": _("Net Paid"), "fieldname": "net_paid", "fieldtype": "Currency", "width": 120},
	]


def get_data(filters):
	conditions = {"is_active": 1}
	for key in ("program", "cohort", "gender", "site"):
		if filters.get(key):
			conditions[key] = filters[key]
	farmers = frappe.get_all(
		"Poultry Farmer",
		filters=conditions,
		fields=["name", "farmer_name", "gender", "is_youth", "cohort", "site"],
		order_by="farmer_name asc",
	)
	if not farmers:
		return []
	names = [f.name for f in farmers]

	flocks = {
		r.farmer: r
		for r in frappe.db.sql(
			"""select farmer, count(*) flocks, sum(initial_bird_count) placed, sum(total_mortality) mortality,
				avg(nullif(fcr, 0)) avg_fcr
			from `tabPoultry Batch` where flock_source='Contract' and farmer in %(f)s group by farmer""",
			{"f": names},
			as_dict=True,
		)
	}
	inputs = dict(
		frappe.db.sql(
			"""select farmer, sum(amount) from `tabPoultry Outgrower Input Issue`
		where docstatus=1 and farmer in %(f)s group by farmer""",
			{"f": names},
		)
	)
	settlements = {
		r.farmer: r
		for r in frappe.db.sql(
			"""select farmer, sum(growing_charge) gc, sum(performance_bonus) bonus, sum(net_payable) net
			from `tabPoultry Outgrower Settlement` where docstatus=1 and farmer in %(f)s group by farmer""",
			{"f": names},
			as_dict=True,
		)
	}

	rows = []
	for f in farmers:
		fl = flocks.get(f.name) or frappe._dict()
		st = settlements.get(f.name) or frappe._dict()
		placed = flt(fl.placed)
		rows.append(
			{
				"farmer": f.name,
				"farmer_name": f.farmer_name,
				"gender": f.gender,
				"is_youth": f.is_youth,
				"cohort": f.cohort,
				"site": f.site,
				"flocks": fl.flocks or 0,
				"birds_placed": placed,
				"mortality_pct": flt(fl.mortality) / placed * 100 if placed else 0,
				"avg_fcr": flt(fl.avg_fcr),
				"inputs_issued": flt(inputs.get(f.name)),
				"growing_charge": flt(st.gc),
				"bonus": flt(st.bonus),
				"net_paid": flt(st.net),
			}
		)
	return rows


def get_chart(data):
	paid = [r for r in data if r["net_paid"]]
	if not paid:
		return None
	return {
		"data": {
			"labels": [r["farmer_name"] for r in paid],
			"datasets": [
				{"name": _("Growing Charge"), "values": [r["growing_charge"] for r in paid]},
				{"name": _("Inputs Recovered"), "values": [r["inputs_issued"] for r in paid]},
				{"name": _("Net Paid"), "values": [r["net_paid"] for r in paid]},
			],
		},
		"type": "bar",
		"fieldtype": "Currency",
		"colors": ["#5e64ff", "#ffa00a", "#28a745"],
	}


def get_summary(data):
	total = len(data)
	women = sum(1 for r in data if r["gender"] == "Female")
	youth = sum(1 for r in data if r["is_youth"])
	return [
		{"label": _("Outgrowers"), "value": total, "indicator": "blue"},
		{
			"label": _("Women"),
			"value": f"{women} ({women / total * 100:.0f}%)" if total else 0,
			"indicator": "purple",
		},
		{
			"label": _("Youth (15-29)"),
			"value": f"{youth} ({youth / total * 100:.0f}%)" if total else 0,
			"indicator": "orange",
		},
		{
			"label": _("Birds Placed"),
			"value": sum(r["birds_placed"] for r in data),
			"indicator": "blue",
			"datatype": "Int",
		},
		{
			"label": _("Net Paid to Outgrowers"),
			"value": sum(r["net_paid"] for r in data),
			"indicator": "green",
			"datatype": "Currency",
		},
	]
