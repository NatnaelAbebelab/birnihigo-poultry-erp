from frappe import _


def get_data():
	return {
		"fieldname": "growing_charge_scheme",
		"non_standard_fieldnames": {},
		"transactions": [
			{"label": _("Usage"), "items": ["Poultry Batch", "Poultry Outgrower Settlement"]},
		],
	}
