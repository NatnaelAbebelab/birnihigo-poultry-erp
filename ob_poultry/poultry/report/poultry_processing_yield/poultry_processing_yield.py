import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = get_data(filters)
	return get_columns(), data, None, get_chart(data), get_summary(data)


def get_columns():
	return [
		{"label": _("Lot"), "fieldname": "lot_number", "fieldtype": "Data", "width": 140},
		{
			"label": _("Processing Batch"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Poultry Processing Batch",
			"width": 140,
		},
		{"label": _("Date"), "fieldname": "processing_date", "fieldtype": "Date", "width": 95},
		{
			"label": _("Flock"),
			"fieldname": "poultry_batch",
			"fieldtype": "Link",
			"options": "Poultry Batch",
			"width": 120,
		},
		{"label": _("Source"), "fieldname": "flock_source", "fieldtype": "Data", "width": 80},
		{"label": _("Birds Received"), "fieldname": "birds_received", "fieldtype": "Int", "width": 100},
		{"label": _("Processed"), "fieldname": "birds_processed", "fieldtype": "Int", "width": 90},
		{"label": _("Condemned %"), "fieldname": "condemned_pct", "fieldtype": "Percent", "width": 100},
		{
			"label": _("Avg Live (kg)"),
			"fieldname": "avg_live_weight_kg",
			"fieldtype": "Float",
			"precision": 3,
			"width": 100,
		},
		{
			"label": _("Live (kg)"),
			"fieldname": "live_weight_kg",
			"fieldtype": "Float",
			"precision": 1,
			"width": 100,
		},
		{
			"label": _("Dressed (kg)"),
			"fieldname": "dressed_weight_kg",
			"fieldtype": "Float",
			"precision": 1,
			"width": 100,
		},
		{"label": _("Dressing %"), "fieldname": "dressing_pct", "fieldtype": "Percent", "width": 90},
		{"label": _("Halal"), "fieldname": "halal_slaughter", "fieldtype": "Check", "width": 60},
		{"label": _("HACCP"), "fieldname": "haccp_status", "fieldtype": "Data", "width": 70},
	]


def get_data(filters):
	conds = {"docstatus": ["<", 2]}
	if filters.from_date and filters.to_date:
		conds["processing_date"] = ["between", [filters.from_date, filters.to_date]]
	if filters.flock_source:
		conds["flock_source"] = filters.flock_source
	return frappe.get_all(
		"Poultry Processing Batch",
		filters=conds,
		order_by="processing_date asc",
		fields=[c["fieldname"] for c in get_columns()],
	)


def get_chart(data):
	if not data:
		return None
	return {
		"data": {
			"labels": [str(r.processing_date) for r in data],
			"datasets": [{"name": _("Dressing %"), "values": [flt(r.dressing_pct, 2) for r in data]}],
		},
		"type": "line",
		"lineOptions": {"regionFill": 1},
	}


def get_summary(data):
	live = sum(flt(r.live_weight_kg) for r in data)
	dressed = sum(flt(r.dressed_weight_kg) for r in data)
	return [
		{"label": _("Lots"), "value": len(data), "indicator": "blue"},
		{
			"label": _("Birds Processed"),
			"value": sum(r.birds_processed or 0 for r in data),
			"indicator": "blue",
			"datatype": "Int",
		},
		{
			"label": _("Dressed Meat (kg)"),
			"value": flt(dressed, 0),
			"indicator": "green",
			"datatype": "Float",
		},
		{
			"label": _("Avg Dressing %"),
			"value": f"{dressed / live * 100:.1f}%" if live else "-",
			"indicator": "green",
		},
		{
			"label": _("HACCP Holds"),
			"value": sum(1 for r in data if r.haccp_status == "Fail"),
			"indicator": "red",
		},
	]
