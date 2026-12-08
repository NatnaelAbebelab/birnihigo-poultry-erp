import frappe
from frappe import _
from frappe.utils import add_days, flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = get_data(filters)
	return get_columns(), data, None, get_chart(data), get_summary(data)


def get_columns():
	return [
		{
			"label": _("Cold Room"),
			"fieldname": "cold_room",
			"fieldtype": "Link",
			"options": "Poultry Cold Room",
			"width": 170,
		},
		{"label": _("Type"), "fieldname": "room_type", "fieldtype": "Data", "width": 110},
		{
			"label": _("Site"),
			"fieldname": "site",
			"fieldtype": "Link",
			"options": "Poultry Site",
			"width": 150,
		},
		{"label": _("Allowed Range"), "fieldname": "range", "fieldtype": "Data", "width": 120},
		{"label": _("Readings"), "fieldname": "readings", "fieldtype": "Int", "width": 85},
		{"label": _("Breaches"), "fieldname": "breaches", "fieldtype": "Int", "width": 85},
		{"label": _("Compliance %"), "fieldname": "compliance_pct", "fieldtype": "Percent", "width": 110},
		{"label": _("Min °C"), "fieldname": "min_t", "fieldtype": "Float", "precision": 1, "width": 75},
		{"label": _("Avg °C"), "fieldname": "avg_t", "fieldtype": "Float", "precision": 1, "width": 75},
		{"label": _("Max °C"), "fieldname": "max_t", "fieldtype": "Float", "precision": 1, "width": 75},
	]


def get_data(filters):
	values = {
		"from": filters.from_date or add_days(frappe.utils.today(), -30),
		"to": add_days(filters.to_date or frappe.utils.today(), 1),
	}
	site_cond = ""
	if filters.site:
		site_cond = "and r.site = %(site)s"
		values["site"] = filters.site
	rows = frappe.db.sql(
		f"""select r.name cold_room, r.room_type, r.site, r.min_temp_c, r.max_temp_c,
			count(l.name) readings, sum(l.status='Breach') breaches,
			min(l.temperature_c) min_t, avg(l.temperature_c) avg_t, max(l.temperature_c) max_t
		from `tabPoultry Cold Room` r
		left join `tabPoultry Cold Chain Log` l on l.cold_room = r.name
			and l.reading_time >= %(from)s and l.reading_time < %(to)s
		where r.is_active = 1 {site_cond}
		group by r.name order by r.name""",
		values,
		as_dict=True,
	)
	for r in rows:
		r.range = f"{flt(r.min_temp_c, 1)} to {flt(r.max_temp_c, 1)} °C"
		r.breaches = int(r.breaches or 0)
		r.compliance_pct = (r.readings - r.breaches) / r.readings * 100 if r.readings else 0
	return rows


def get_chart(data):
	if not data:
		return None
	return {
		"data": {
			"labels": [r.cold_room for r in data],
			"datasets": [{"name": _("Compliance %"), "values": [flt(r.compliance_pct, 1) for r in data]}],
		},
		"type": "bar",
		"colors": ["#28a745"],
	}


def get_summary(data):
	readings = sum(r.readings for r in data)
	breaches = sum(r.breaches for r in data)
	return [
		{"label": _("Cold Rooms"), "value": len(data), "indicator": "blue"},
		{"label": _("Readings"), "value": readings, "indicator": "blue"},
		{"label": _("Breaches"), "value": breaches, "indicator": "red" if breaches else "green"},
		{
			"label": _("Overall Compliance"),
			"value": f"{(readings - breaches) / readings * 100:.1f}%" if readings else "-",
			"indicator": "green",
		},
	]
